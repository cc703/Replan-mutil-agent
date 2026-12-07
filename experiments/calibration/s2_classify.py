"""Deterministic replay of S2 event coverage without IO or solving."""

from datetime import datetime, timezone
from typing import Any

from experiments.calibration.occupancy import open_intervals, setup_slots
from experiments.calibration.s0_events import candidates, matches
from experiments.calibration.s1_records import S1Cell
from experiments.cases import _post
from experiments.contracts import Case
from experiments.events import direct_affected
from scheduler_core.models import Plan, ReplanParams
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


def replay_event(
    cell: S1Cell, base: Plan, severity: str, limit: int, deadline: datetime | None = None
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
    witnesses = [
        (route, witness)
        for route, witness in (("reference", cell.reference), ("alternate", cell.alternate))
        if validate(instance, witness).passed
    ]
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
        for route, witness in witnesses:
            if any(
                a.device_id == event.device_id
                and a.start - setup_slots(instance, a.device_id, tasks[task_id].type) < event.end
                and event.start < a.end
                for task_id, a in witness.assignments.items()
            ):
                continue
            post = _post(case, event)
            candidate = witness.model_copy(update={"parent_id": base.id})
            report = validate(post.instance, candidate, base=base, context=post.context)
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
