"""Adapters for existing scheduling methods."""

from time import perf_counter
from scheduler_core.baselines.b2 import b2, b2s
from scheduler_core.baselines.b3 import b3
from scheduler_core.replanning.pool import replan_candidates
from scheduler_core.solve_initial import solve_initial_detailed
from .config import ExperimentConfig
from .contracts import Case, MethodResult


def execute_method(case: Case, method: str, config: ExperimentConfig) -> MethodResult:
    """Execute one method with the case's post-applied inputs."""
    del config
    started = perf_counter()
    c = case.model_copy(deep=True)
    if method == "edd":
        return initial_edd(c)
    if method in ("no_impact", "lexicographic"):
        from .ablations import solve_ablation

        return solve_ablation(
            c, no_impact=method == "no_impact", lexicographic=method == "lexicographic"
        )
    if method == "cp_sat":
        initial = solve_initial_detailed(
            c.instance,
            time_limit_s=c.params.total_budget_s,
            num_workers=c.params.num_workers,
            seed=c.params.seed,
        )
        return MethodResult(
            status="ok" if initial.plan else "no_plan",
            plan=initial.plan,
            solver_status=initial.status,
            gap=initial.gap,
            elapsed_s=perf_counter() - started,
            reason="; ".join(initial.reasons) or None,
        )
    if c.base is None or c.context is None:
        return MethodResult(status="error", plan=None, reason="base and context required")
    if method == "b3":
        plan = b3(c.instance, c.base, c.events, c.context, c.params)
        return MethodResult(
            status="ok" if plan else "no_plan", plan=plan, elapsed_s=perf_counter() - started
        )
    if method in ("b2", "no_expansion"):
        result = (b2 if method == "b2" else b2s)(c.instance, c.base, c.events, c.context, c.params)
    elif method in ("m", "no_stability"):
        if method == "no_stability":
            c.params = c.params.model_copy(
                update={"beta_moved": 0.0, "beta_switched": 0.0, "beta_shift": 0.0}
            )
        result = replan_candidates(
            c.instance,
            c.base,
            c.events,
            c.params,
            context=c.context,
            post_applied=True,
            diagnose_on_infeasible=False,
        )
    else:
        return MethodResult(status="error", plan=None, reason=f"unsupported method: {method}")
    candidate = next(
        (x for x in result.candidates if x.label and "均衡" in x.label.split("·")), None
    )
    if candidate is None and result.candidates:
        candidate = result.candidates[0]
    return MethodResult(
        status="ok" if candidate else ("timeout" if result.status == "TIMEOUT" else "no_plan"),
        plan=candidate.plan if candidate else None,
        solver_status=result.status,
        level=candidate.level if candidate else result.level_reached,
        elapsed_s=perf_counter() - started,
        extras={
            "selection": "balanced_or_first",
            "weights": list(candidate.weights) if candidate else [],
        },
    )


def initial_edd(case: Case) -> MethodResult:
    """Schedule topologically ready tasks by earliest deadline using the greedy placer."""
    from scheduler_core.solving.hint import build_hint
    from scheduler_core.validate import validate

    started = perf_counter()
    inst = case.instance.model_copy(deep=True)
    if any(t.status != "PENDING" for t in inst.tasks):
        return MethodResult(status="error", plan=None, reason="EDD requires pending tasks")
    tasks = {task.id: task for task in inst.tasks}
    incoming: dict[str, set[str]] = {tid: set() for tid in tasks}
    for edge in inst.precedences:
        incoming[edge.succ].add(edge.pred)
    ordered: list[str] = []
    remaining = set(tasks)
    while remaining:
        ready = [tid for tid in remaining if not (incoming[tid] & remaining)]
        if not ready:
            return MethodResult(status="no_plan", plan=None, reason="cyclic precedence")
        chosen = min(
            ready,
            key=lambda tid: (
                tasks[tid].deadline is None,
                tasks[tid].deadline if tasks[tid].deadline is not None else 0,
                tid,
            ),
        )
        ordered.append(chosen)
        remaining.remove(chosen)
    plan = build_hint(inst, ordered, started + case.params.total_budget_s)
    if plan is None:
        return MethodResult(
            status="no_plan",
            plan=None,
            elapsed_s=perf_counter() - started,
            reason="greedy placement failed or exhausted budget",
        )
    report = validate(inst, plan)
    return MethodResult(
        status="ok" if report.passed else "invalid",
        plan=plan,
        elapsed_s=perf_counter() - started,
        reason=None if report.passed else report.model_dump_json(),
    )
