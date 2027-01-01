"""Deterministic replay of S1 event coverage without IO or solving."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from experiments.calibration.occupancy import open_intervals, setup_slots
from experiments.calibration.s0_events import candidates, matches
from experiments.calibration.s1_records import S1Cell
from experiments.cases import _post as _post
from experiments.contracts import Case
from experiments.events import direct_affected
from scheduler_core.models import DeviceOutage, Instance, Plan, ReplanParams, ValidationReport
from scheduler_core.validate import validate

LEVELS = ("light", "medium", "heavy")


def _row(status: str) -> dict[str, Any]:
    return {
        "status": status,
        "methods_status": "NOT_RUN",
        "method_reason": "coverage diagnostic",
        "scanned": 0,
        "matched": 0,
        "capacity_rejected": 0,
    }


def unavailable_events(status: str) -> dict[str, dict[str, Any]]:
    """Create three explicit non-evaluated rows."""
    return {level: _row(status) for level in LEVELS}


def _replay_event(
    cell: S1Cell,
    base: Plan,
    severity: str,
    limit: int,
    deadline: datetime | None,
    stats: ReplayStats,
) -> dict[str, Any]:
    """Recompute ordered windows, exact capacity losses, and recovery witnesses."""
    instance = cell.instance
    assert instance is not None and cell.reference is not None and cell.alternate is not None
    case = Case(
        case_id=cell.case_id,
        experiment="e2",
        scale=cell.scale.lower(),
        seed=cell.seed,
        repeat=0,
        factor="method",
        factor_value="default",
        severity=severity,
        slot_minutes=instance.axis.slot_minutes,
        instance=instance,
        base=base,
        events=[],
        context=None,
        params=ReplanParams(seed=cell.seed, total_budget_s=10, num_workers=8),
        metadata={},
    )
    frozen_instance = instance.model_copy(deep=True)
    frozen_base = base.model_copy(deep=True)
    frozen_witnesses = {
        "reference": cell.reference.model_copy(deep=True),
        "alternate": cell.alternate.model_copy(deep=True),
    }
    proofs: dict[str, str] = {}
    bounds = cell.bounds["class_bounds"][severity]
    devices = {d["device_id"]: d for d in bounds["devices"]}
    row = _row("CLASS_NOT_HIT")
    open_by_device = {
        d.id: open_intervals(
            instance.axis.horizon_slots,
            [(w.start, w.end) for w in instance.blocked if w.device_id == d.id],
        )
        for d in instance.devices
    }
    tasks = {t.id: t for t in instance.tasks}
    capacity = sum(b - a for windows in open_by_device.values() for a, b in windows)
    for event in candidates(base, cell.regions)[:limit]:
        if deadline is not None and datetime.now(timezone.utc) >= deadline:
            row["status"] = "BUDGET_EXHAUSTED"
            return row
        row["scanned"] += 1
        hit, waiting = direct_affected(base, instance, event)
        if not matches(severity, hit, waiting):
            continue
        row["matched"] += 1
        loss = sum(
            max(0, min(b, event.end) - max(a, event.start))
            for a, b in open_by_device[event.device_id]
        )
        bound = devices[event.device_id]
        if bounds["proved"] and (bound["min_loss"] is None or loss < bound["min_loss"]):
            raise ValueError("conditional class proof contradicts actual window")
        if capacity - loss < cell.bounds["occupancy"]:
            row["capacity_rejected"] += 1
            continue
        for route, witness in (("reference", cell.reference), ("alternate", cell.alternate)):
            if any(
                a.device_id == event.device_id
                and a.start - setup_slots(instance, a.device_id, tasks[task_id].type) < event.end
                and event.start < a.end
                for task_id, a in witness.assignments.items()
            ):
                continue
            stats.post_calls += 1
            post = _post(case, event)
            candidate = witness.model_copy(update={"parent_id": base.id})
            eligible = _eligible(
                instance,
                frozen_instance,
                base,
                frozen_base,
                witness,
                frozen_witnesses[route],
                case,
                post,
                event,
                candidate,
            )
            if eligible and route in proofs and _late(post.instance, candidate, proofs[route]):
                stats.proof_hits += 1
                continue
            stats.validate_calls += 1
            report = validate(post.instance, candidate, base=base, context=post.context)
            if eligible:
                task_id = _proof_task(report, post.instance, candidate)
                if task_id is not None:
                    proofs[route] = task_id
            if report.passed:
                if bounds["proved"]:
                    raise ValueError("conditional class proof contradicts accepted witness")
                row.update(
                    status="ACCEPTED",
                    event=event.model_dump(mode="json"),
                    hit=hit,
                    waiting=waiting,
                    witness=candidate.model_dump(mode="json"),
                    witness_route=route,
                    validation=report.model_dump(mode="json"),
                )
                return row
    if bounds["proved"]:
        row["status"] = "CLASS_PROVEN_NONRECOVERABLE_CONDITIONAL"
    elif row["matched"]:
        row["status"] = (
            "CLASS_HIT_EVENT_CERT_INFEASIBLE"
            if row["capacity_rejected"] == row["matched"]
            else "CLASS_HIT_NO_WITNESS"
        )
    return row


@dataclass
class ReplayStats:
    """Physical calls and fixed-deadline proof hits for one replay."""

    post_calls: int = 0
    validate_calls: int = 0
    proof_hits: int = 0


def _late(instance: Instance, candidate: Plan, task_id: str) -> bool:
    tasks = [task for task in instance.tasks if task.id == task_id]
    assignment = candidate.assignments.get(task_id)
    return (
        len(tasks) == 1
        and assignment is not None
        and assignment.task_id == task_id
        and tasks[0].deadline is not None
        and assignment.end > tasks[0].deadline
    )


def _proof_task(report: ValidationReport, instance: Instance, candidate: Plan) -> str | None:
    if report.passed:
        return None
    for violation in report.violations:
        if (
            violation.code == "V5"
            and violation.detail == "reason=DEADLINE_EXCEEDED;"
            and len(violation.task_ids) == 1
            and _late(instance, candidate, violation.task_ids[0])
        ):
            return violation.task_ids[0]
    return None


def _eligible(
    instance: Instance,
    frozen_instance: Instance,
    base: Plan,
    frozen_base: Plan,
    witness: Plan,
    frozen_witness: Plan,
    case: Case,
    post: Case,
    event: DeviceOutage,
    candidate: Plan,
) -> bool:
    context = post.context
    return (
        type(event) is DeviceOutage
        and case.instance == frozen_instance
        and instance == frozen_instance
        and base == frozen_base
        and case.base == frozen_base
        and witness == frozen_witness
        and candidate == frozen_witness.model_copy(update={"parent_id": frozen_base.id})
        and post.base == frozen_base
        and post.events == [event]
        and post.instance.tasks == frozen_instance.tasks
        and context is not None
        and context.snapshot is not None
        and not context.snapshot.records
        and not context.deadline_authorizations
    )


def replay_event(
    cell: S1Cell, base: Plan, severity: str, limit: int, deadline: datetime | None = None
) -> dict[str, Any]:
    """Replay with the same inputs and result as S1, using a narrow V5 proof."""
    return _replay_event(cell, base, severity, limit, deadline, ReplayStats())


def replay_event_with_stats(
    cell: S1Cell, base: Plan, severity: str, limit: int, deadline: datetime | None = None
) -> tuple[dict[str, Any], ReplayStats]:
    """Replay and return physical call counts without altering the result schema."""
    stats = ReplayStats()
    return _replay_event(cell, base, severity, limit, deadline, stats), stats
