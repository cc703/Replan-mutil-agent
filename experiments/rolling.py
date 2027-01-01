"""Rolling simulation over the same exogenous event schedule for every method."""

from collections import Counter
from collections.abc import Callable, Sequence
from time import perf_counter

from pydantic import JsonValue, TypeAdapter

from scheduler_core.models import DeviceOutage, Event, Instance, Plan, TaskOverrun
from scheduler_core.replanning.events import is_completed_overrun
from scheduler_core.validation_context import FrozenEndChange, ValidationContext
from simulator.engine import Simulator
from simulator.events import SimEvent
from simulator.log import ReplanResultRecord, content_hash, parse_log

from .config import ExperimentConfig
from .contracts import Case, MethodResult, Status

Executor = Callable[[Case, str, ExperimentConfig], MethodResult]
_JSON_METRICS: TypeAdapter[dict[str, JsonValue]] = TypeAdapter(dict[str, JsonValue])


def _event_schedule(case: Case) -> list[tuple[int, Event]]:
    schedule: list[tuple[int, Event]] = []
    for event in case.events:
        if isinstance(event, DeviceOutage):
            at = event.start
        elif isinstance(event, TaskOverrun):
            raise ValueError("rolling task overruns must originate from observed execution")
        else:
            releases = {task.release for task in event.tasks}
            if len(releases) != 1:
                raise ValueError("urgent batch requires one shared release time")
            at = next(iter(releases))
        if not case.instance.now <= at < case.instance.axis.horizon_slots:
            raise ValueError("external event is outside the simulation horizon")
        schedule.append((at, event))
    return sorted(schedule, key=lambda item: item[0])


def _callback_context(
    context: ValidationContext, base: Plan, batch: Sequence[SimEvent], method: str, inst: Instance
) -> ValidationContext:
    """Bind observed overruns to single-candidate methods.

    The candidate-pool method binds each generated candidate internally.
    Simulator's adoption gate independently rebuilds authoritative evidence.
    """
    candidate_id = f"{base.id}.replan" if method == "b2" else f"{base.id}.b3"
    updated = context.model_copy(deep=True)
    for event in batch:
        payload = event.payload
        if not isinstance(payload, TaskOverrun):
            continue
        if is_completed_overrun(inst, base, payload, context):
            assert context.snapshot is not None
            record = next(r for r in context.snapshot.records if r.task_id == payload.task_id)
            if (
                event.kind != "TASK_OVERRUN"
                or event.task_id != payload.task_id
                or not record.start <= event.time < payload.new_end
            ):
                raise ValueError("inconsistent completed overrun event")
            continue
        if method not in {"b2", "b3"}:
            continue
        old = base.assignments.get(payload.task_id)
        task = next((t for t in inst.tasks if t.id == payload.task_id), None)
        if old is None or task is None or task.status != "RUNNING" or payload.new_end <= old.end:
            continue
        if any(change.task_id == payload.task_id for change in updated.end_changes):
            continue
        updated.end_changes.append(
            FrozenEndChange(
                task_id=payload.task_id,
                plan_id=candidate_id,
                base_plan_id=base.id,
                old_end=old.end,
                new_end=payload.new_end,
                event_id=f"overrun:{event.seq}",
                acted_at=event.time,
            )
        )
    return updated


def _rolling_totals(
    log: bytes, initial: Plan, engine_metrics: dict[str, JsonValue]
) -> tuple[dict[str, JsonValue], Counter[str]]:
    current = initial
    moved = switched = 0
    outcomes: Counter[str] = Counter()
    for entry in parse_log(log):
        if not isinstance(entry, ReplanResultRecord):
            continue
        outcomes[entry.result] += 1
        if entry.result != "adopted" or entry.plan_json is None:
            continue
        adopted = Plan.model_validate_json(entry.plan_json)
        common = current.assignments.keys() & adopted.assignments.keys()
        moved += sum(current.assignments[t].start != adopted.assignments[t].start for t in common)
        switched += sum(
            current.assignments[t].device_id != adopted.assignments[t].device_id for t in common
        )
        current = adopted
    adopted_count = outcomes["adopted"]
    return {
        **engine_metrics,
        "cumulative_moved": moved,
        "cumulative_switched": switched,
        "average_moved_per_adoption": moved / adopted_count if adopted_count else None,
        "replan_attempts": outcomes.total(),
    }, outcomes


def run_rolling(
    case: Case,
    method: str,
    config: ExperimentConfig,
    *,
    execute: Executor,
) -> MethodResult:
    """Apply a shared external event schedule and record after-the-fact adoption metrics."""
    started = perf_counter()
    if case.base is None:
        return MethodResult(status="no_plan", plan=None, reason="missing_initial_plan")

    statuses: Counter[str] = Counter()
    solve_seconds = 0.0

    def callback(
        instance: Instance, base: Plan, batch: list[SimEvent], context: ValidationContext
    ) -> Plan | None:
        nonlocal solve_seconds
        evidence = _callback_context(context, base, batch, method, instance)
        step = case.model_copy(
            deep=True,
            update={
                "instance": instance,
                "base": base,
                "events": [record.payload for record in batch if record.payload is not None],
                "context": evidence,
            },
        )
        result = execute(step, method, config)
        statuses[result.status] += 1
        solve_seconds += result.elapsed_s
        return result.plan if result.status == "ok" else None

    schedule = _event_schedule(case)
    scenario = config.scenario.model_copy(update={"fault_enabled": False, "urgent_enabled": False})
    simulator = Simulator(
        case.instance, case.base, scenario, None, case.seed, scheduler_with_context=callback
    )
    for at, event in schedule:
        simulator.inject(event, at)
    result = simulator.run(case.instance.axis.horizon_slots)
    metrics, outcomes = _rolling_totals(
        result.log, case.base, _JSON_METRICS.validate_python(result.metrics)
    )
    metrics["solve_seconds"] = solve_seconds
    validation_passed = (
        outcomes["rejected"] == 0 if outcomes["adopted"] or outcomes["rejected"] else None
    )
    reason = None
    status: Status = "ok"
    if outcomes["rejected"]:
        status, reason = "invalid", "simulator_rejected_candidate"
    elif outcomes.total() == 0:
        status, reason = "no_plan", "rolling_no_replan_triggered"
    elif outcomes["adopted"] == 0:
        status, reason = "no_plan", "rolling_no_replan_adopted"
    return MethodResult(
        status=status,
        plan=result.final_plan,
        elapsed_s=perf_counter() - started,
        reason=reason,
        extras={
            "simulation_log": result.log.decode("utf-8"),
            "rolling_metrics": metrics,
            "external_sha256": content_hash(schedule),
            "validation_passed": validation_passed,
            "replan_attempts": outcomes.total(),
            "attempt_statuses": dict(statuses),
        },
    )
