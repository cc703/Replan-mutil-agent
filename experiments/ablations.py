"""Experiment-only neighborhood and exact lexicographic adapters."""

from fractions import Fraction
from math import gcd, lcm
from time import perf_counter
from functools import reduce
from typing import cast
from pydantic import JsonValue

from scheduler_core.impact import analyze_impact, neighborhoods
from scheduler_core.models import (
    Candidate,
    DeviceOutage,
    ImpactReport,
    Instance,
    ReplanParams,
    TaskOverrun,
    UrgentInsert,
)
from scheduler_core.validation.index import build_index
from scheduler_core.validation.execution import check_snapshot
from scheduler_core.validation.report import ViolationCollector
from scheduler_core.replanning.events import prepare_post
from scheduler_core.replanning.model import solve_neighborhood
from scheduler_core.replanning.objective import objective_coefficients
from scheduler_core.replanning.pool import _candidate_context, _make_candidate
from scheduler_core.pareto import select_candidates
from .contracts import Case, MethodResult


def direct_impact(case: Case) -> ImpactReport:
    """Collect only direct event impacts; never compute transitive closure."""
    assert case.base is not None and case.context is not None
    inst, base, context = case.instance, case.base, case.context
    collector = ViolationCollector()
    idx = build_index(inst, base, base, context, collector)
    check_snapshot(inst, base, base, context, idx, collector)
    if collector.report().violations:
        raise ValueError("invalid execution evidence")
    movable = {t.id for t in inst.tasks if t.status in ("PENDING", "SCHEDULED")} - idx.frozen
    reasons = {tid: "new task" for tid in sorted(movable - base.assignments.keys())}
    for event in case.events:
        if isinstance(event, DeviceOutage):
            for tid, a in sorted(base.assignments.items()):
                if (
                    tid in movable
                    and a.device_id == event.device_id
                    and a.start < event.end
                    and event.start < a.end
                ):
                    reasons.setdefault(tid, f"outage:{event.device_id}")
        elif isinstance(event, TaskOverrun):
            old = base.assignments.get(event.task_id)
            if old is None:
                raise ValueError("overrun task absent from base")
            for tid, a in sorted(base.assignments.items()):
                if tid in movable and a.device_id == old.device_id and a.start >= old.end:
                    reasons.setdefault(tid, f"overrun:{event.task_id}")
        else:
            for task in event.tasks:
                for tid, a in sorted(base.assignments.items()):
                    end = task.deadline if task.deadline is not None else inst.axis.horizon_slots
                    if (
                        tid in movable
                        and a.device_id in task.compatible_devices
                        and a.start < end
                        and task.release < a.end
                    ):
                        reasons.setdefault(tid, f"urgent:{task.id}")
    affected = set(reasons)
    return ImpactReport(
        frozen=idx.frozen, affected=affected, unaffected=movable - affected, reasons=reasons
    )


def lexicographic_params(inst: Instance, params: ReplanParams, urgent_count: int) -> ReplanParams:
    """Construct exact dominating integer objective weights, checking model bounds."""
    tasks = [t for t in inst.tasks if t.status in ("PENDING", "SCHEDULED", "RUNNING", "DONE")]
    h, n = inst.axis.horizon_slots, len(tasks)
    beta = [
        Fraction(str(params.beta_moved)),
        Fraction(str(params.beta_switched)),
        Fraction(str(params.beta_shift)) / h,
    ]
    stability_den = lcm(*(x.denominator for x in beta))
    # Multiplying by this factor makes every nonzero stability difference exceed
    # the full range of the fixed urgent-end tie-breaker.
    multiplier = stability_den * (urgent_count * h + 1)
    stable_bound = n * (beta[0] + beta[1] + h * beta[2]) * multiplier
    weight_den = lcm(*(Fraction(str(t.weight)).denominator for t in tasks)) if tasks else 1
    alpha = (int(stable_bound) + urgent_count * h + 1) * weight_den
    p = params.model_copy(
        update={
            "alpha": float(alpha),
            "beta_moved": float(beta[0] * multiplier),
            "beta_switched": float(beta[1] * multiplier),
            "beta_shift": float(beta[2] * h * multiplier),
            "gamma": 1.0,
        }
    )
    expected = [beta[0] * multiplier, beta[1] * multiplier, beta[2] * h * multiplier]
    actual = [
        Fraction(str(p.beta_moved)),
        Fraction(str(p.beta_switched)),
        Fraction(str(p.beta_shift)),
    ]
    if actual != expected or Fraction(str(p.alpha)) != alpha:
        raise ValueError("lexicographic weights cannot be represented exactly")
    coeff, _ = objective_coefficients(
        p.alpha,
        p.beta_moved,
        p.beta_switched,
        p.beta_shift,
        p.gamma,
        h,
        [t.weight for t in tasks],
        urgent_count,
    )
    stability = coeff[n : n + 3]
    urgent_bound = urgent_count * h * coeff[n + 3]
    stability_quantum = reduce(gcd, stability, 0)
    stability_bound = n * (stability[0] + stability[1] + h * stability[2])
    tard_quantum = reduce(gcd, coeff[:n], 0)
    if (stability_quantum and stability_quantum <= urgent_bound) or (
        tard_quantum and tard_quantum <= stability_bound + urgent_bound
    ):
        raise ValueError("lexicographic dominance cannot be proven within safe bounds")
    return p


def solve_ablation(
    case: Case, *, no_impact: bool = False, lexicographic: bool = False
) -> MethodResult:
    """Use the same level-by-grid search and shared wall budget as the M pool."""
    started = perf_counter()
    if case.base is None or case.context is None:
        return MethodResult(status="error", plan=None, reason="base and context required")
    post = prepare_post(case.instance, case.base, case.events, case.context)
    impact = (
        direct_impact(case)
        if no_impact
        else analyze_impact(
            post, case.base, case.events, case.params.window_slots, context=case.context
        )
    )
    levels = neighborhoods(post, case.base, impact, case.params.window_slots)
    urgent = {
        task.id for event in case.events if isinstance(event, UrgentInsert) for task in event.tasks
    }
    try:
        lex_params = lexicographic_params(post, case.params, len(urgent)) if lexicographic else None
    except ValueError as exc:
        return MethodResult(
            status="error",
            plan=None,
            reason=f"lexicographic objective: {exc}",
            elapsed_s=perf_counter() - started,
        )
    jobs = [
        (level, i, pair)
        for level in range(case.params.max_level + 1)
        for i, pair in enumerate(case.params.weight_grid)
    ]
    pool = []
    statuses = {}
    reached = None
    level3 = []
    jobs_attempted = 0
    for index, (level, grid_index, pair) in enumerate(jobs):
        remaining = case.params.total_budget_s - (perf_counter() - started)
        if remaining <= 0:
            break
        candidate_id = f"{case.base.id}.replan.l{level}.w{grid_index}"
        context = _candidate_context(case.context, candidate_id, case.base, post, case.events)
        params = lex_params or case.params.model_copy(
            update={
                "alpha": pair[0],
                "beta_moved": case.params.beta_moved * pair[1],
                "beta_switched": case.params.beta_switched * pair[1],
                "beta_shift": case.params.beta_shift * pair[1],
            }
        )
        remaining = case.params.total_budget_s - (perf_counter() - started)
        if remaining <= 0:
            break
        jobs_attempted += 1
        raw = solve_neighborhood(
            post,
            case.base,
            levels[level],
            impact.frozen,
            context,
            urgent,
            params,
            remaining / (len(jobs) - index),
        )
        reached = level
        if raw.status == "MODEL_INVALID":
            raise RuntimeError("invalid CP-SAT model")
        if level == 3:
            level3.append(raw.status)
        if raw.assignments is not None:
            if perf_counter() - started >= case.params.total_budget_s:
                break
            candidate = _make_candidate(
                post,
                case.base,
                raw.assignments,
                level,
                pair,
                case.params,
                urgent,
                candidate_id,
                perf_counter() - started,
                levels[level],
                context,
            )
            pool.append(candidate)
            statuses[candidate_id] = raw.status
    if pool:
        if lexicographic:
            tasks = {task.id: task for task in post.tasks}

            base = case.base

            def lex_key(c: Candidate) -> tuple[Fraction, Fraction, int, int, str]:
                assignments = c.plan.assignments
                tard = sum(
                    (
                        Fraction(str(tasks[tid].weight))
                        * max(0, assignment.end - (tasks[tid].deadline or 0))
                        for tid, assignment in assignments.items()
                        if tasks[tid].deadline is not None
                    ),
                    Fraction(),
                )
                comparable = assignments.keys() & base.assignments.keys()
                stability = sum(
                    (
                        Fraction(str(case.params.beta_moved))
                        * (assignments[tid].start != base.assignments[tid].start)
                        + Fraction(str(case.params.beta_switched))
                        * (assignments[tid].device_id != base.assignments[tid].device_id)
                        + Fraction(str(case.params.beta_shift))
                        * abs(assignments[tid].start - base.assignments[tid].start)
                        / post.axis.horizon_slots
                        for tid in comparable
                    ),
                    Fraction(),
                )
                urgent_end = sum(assignments[tid].end for tid in urgent if tid in assignments)
                return tard, stability, urgent_end, c.level, c.plan.id

            chosen = min(pool, key=lex_key)
        else:
            candidates = select_candidates(pool, max_n=5)
            chosen = next(
                (c for c in candidates if c.label and "均衡" in c.label.split("·")), candidates[0]
            )
        status = statuses[chosen.plan.id]
        effective = lex_params or case.params.model_copy(
            update={
                "alpha": chosen.weights[0],
                "beta_moved": case.params.beta_moved * chosen.weights[1],
                "beta_switched": case.params.beta_switched * chosen.weights[1],
                "beta_shift": case.params.beta_shift * chosen.weights[1],
            }
        )
        return MethodResult(
            status="ok",
            plan=chosen.plan,
            solver_status=status,
            level=chosen.level,
            elapsed_s=perf_counter() - started,
            extras={
                "objective": "lexicographic" if lexicographic else "weighted",
                "incumbent_only": status != "OPTIMAL",
                "direct_tasks": cast(list[JsonValue], sorted(impact.affected)),
                "selection": "lexicographic" if lexicographic else "balanced_or_first",
                "weights": list(chosen.weights),
                "jobs_attempted": jobs_attempted,
                "effective_weights": {
                    "alpha": effective.alpha,
                    "beta_moved": effective.beta_moved,
                    "beta_switched": effective.beta_switched,
                    "beta_shift": effective.beta_shift,
                    "gamma": effective.gamma,
                },
            },
        )
    infeasible = len(level3) == len(case.params.weight_grid) and all(
        x == "INFEASIBLE" for x in level3
    )
    return MethodResult(
        status="no_plan" if infeasible else "timeout",
        plan=None,
        solver_status="INFEASIBLE" if infeasible else "TIMEOUT",
        level=reached,
        elapsed_s=perf_counter() - started,
    )
