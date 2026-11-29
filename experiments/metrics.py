"""Independent per-case experiment measurements."""

import json
from typing import Any, Literal, cast

from scheduler_core.models import UrgentInsert
from scheduler_core.validate import validate
from experiments.contracts import Case, MethodResult, ResultRow, input_hash, event_hash


def measure(
    case: Case,
    method: str,
    result: MethodResult,
    *,
    source: Literal["offline", "online", "stub"] = "offline",
) -> ResultRow:
    """Measure generated plan against independent validation; never modify inputs."""
    rolling = case.experiment == "e3"
    generated = result.plan is not None and (
        not rolling or result.status not in {"no_plan", "skipped"}
    )
    valid: bool | None = None
    violations = None
    quality: dict[str, Any] = {}
    extras: dict[str, Any] = dict(result.extras)
    extras.pop("simulation_log", None)
    if generated and result.plan is not None:
        if rolling:
            valid = cast(bool | None, extras.get("validation_passed"))
            rolling_metrics = extras.get("rolling_metrics", {})
            if valid is True:
                quality.update(
                    tardiness=rolling_metrics.get("realized_tardiness"),
                    moved=rolling_metrics.get("cumulative_moved"),
                    switched=rolling_metrics.get("cumulative_switched"),
                    mean_shift=rolling_metrics.get("plan_deviation_mean"),
                )
        else:
            report = validate(case.instance, result.plan, base=case.base, context=case.context)
            valid, violations = report.passed, len(report.violations)
            assignments = result.plan.assignments
            if case.experiment == "e1":
                extras["makespan_slots"] = max((a.end for a in assignments.values()), default=0)
            tasks = {t.id: t for t in case.instance.tasks}
            quality["tardiness"] = float(
                sum(
                    tasks[t].weight * max(0, a.end - cast(int, tasks[t].deadline))
                    for t, a in assignments.items()
                    if t in tasks and tasks[t].deadline is not None
                )
            )
            urgent = {t.id for e in case.events if isinstance(e, UrgentInsert) for t in e.tasks}
            delays = {
                t: assignments[t].end - cast(int, tasks[t].deadline)
                for t in urgent
                if t in assignments and t in tasks and tasks[t].deadline is not None
            }
            extras["urgent_delays"] = delays
            quality["urgent_delay"] = float(sum(delays.values())) if delays else None
            if case.base is not None:
                common = assignments.keys() & case.base.assignments.keys()
                shifts = [
                    abs(assignments[t].start - case.base.assignments[t].start)
                    for t in common
                    if assignments[t].start != case.base.assignments[t].start
                ]
                quality.update(
                    moved=float(len(shifts)),
                    switched=float(
                        sum(
                            assignments[t].device_id != case.base.assignments[t].device_id
                            for t in common
                        )
                    ),
                    mean_shift=float(sum(shifts) / len(shifts)) if shifts else 0.0,
                )
    return ResultRow(
        case_id=case.case_id,
        experiment=case.experiment,
        scale=case.scale,
        seed=case.seed,
        repeat=case.repeat,
        factor=case.factor,
        factor_value=case.factor_value,
        severity=case.severity,
        slot_minutes=case.slot_minutes,
        method=method,
        source=source,
        status=result.status,
        solver_status=result.solver_status,
        reason=result.reason,
        input_sha256=input_hash(case),
        event_sha256=event_hash(case),
        elapsed_s=None if result.status == "skipped" else result.elapsed_s,
        generated=generated,
        valid=valid,
        violations=violations,
        level=result.level,
        gap=result.gap,
        extra_json=json.dumps(extras, ensure_ascii=False, sort_keys=True, allow_nan=False),
        **quality,
    )
