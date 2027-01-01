"""Independent checks of accepted matrix plans and event recovery evidence."""

from typing import Any

from experiments.calibration.s1_bounds import calculate_bounds
from experiments.calibration.s1_records import S1Cell
from experiments.cases import _post
from experiments.contracts import Case
from experiments.events import direct_affected
from scheduler_core.models import DeviceOutage, Plan, ReplanParams
from scheduler_core.validate import validate


def check_cell(cell: S1Cell) -> None:
    """Validate every available construction witness and capacity proof premises."""
    if cell.instance is None:
        if cell.status == "CONSTRUCTED" or cell.reference is not None or cell.alternate is not None:
            raise ValueError("inconsistent unavailable cell")
        return
    if cell.status != "CONSTRUCTED" or cell.reference is None or cell.alternate is None:
        raise ValueError("incomplete constructed cell")
    if calculate_bounds(cell.instance, cell.target, 1) != cell.bounds:
        raise ValueError("capacity bounds mismatch")
    if not validate(cell.instance, cell.reference).passed:
        raise ValueError("invalid construction reference")


def check_accepted(cell: S1Cell, initial: dict[str, Any], level: str, row: dict[str, Any]) -> None:
    """Rebuild the post-event facts, then independently validate the archived witness."""
    if cell.instance is None or initial.get("status") != "certified":
        raise ValueError("accepted event without certified baseline")
    result = initial.get("result")
    if not isinstance(result, dict) or result.get("status") not in ("FEASIBLE", "OPTIMAL"):
        raise ValueError("invalid baseline result")
    base = Plan.model_validate(result["plan"])
    report = validate(cell.instance, base)
    if not report.passed or initial.get("validation") != report.model_dump(mode="json"):
        raise ValueError("invalid certified baseline")
    event = DeviceOutage.model_validate(row["event"])
    hits, waiting = direct_affected(base, cell.instance, event)
    valid = (
        hits > 0
        and {
            "light": 100 * hits < 10 * waiting,
            "medium": 10 * waiting <= 100 * hits <= 30 * waiting,
            "heavy": 100 * hits > 30 * waiting,
        }[level]
    )
    if not valid or (row.get("hit"), row.get("waiting")) != (hits, waiting):
        raise ValueError("event severity mismatch")
    pre = Case(
        case_id=cell.case_id,
        experiment="e2",
        scale=cell.scale.lower(),
        seed=cell.seed,
        repeat=0,
        factor="method",
        factor_value="default",
        severity=level,
        slot_minutes=cell.instance.axis.slot_minutes,
        instance=cell.instance,
        base=base,
        events=[],
        context=None,
        params=ReplanParams(seed=cell.seed, total_budget_s=10, num_workers=8),
        metadata={},
    )
    post = _post(pre, event)
    witness = Plan.model_validate(row["witness"])
    if witness.parent_id != base.id:
        raise ValueError("witness parent mismatch")
    recovery = validate(post.instance, witness, base=base, context=post.context)
    if not recovery.passed or row.get("validation") != recovery.model_dump(mode="json"):
        raise ValueError("invalid recovery witness or context")


def replay_for_audit(cell: S1Cell, base: Plan, level: str, saved: dict[str, Any]) -> dict[str, Any]:
    """Recompute the searched prefix without a solver or deadline."""
    from experiments.calibration.s0_events import candidates, certify_event
    from experiments.calibration.s1_classify import replay_event
    from experiments.calibration.s2_audit import check_scanned

    budget = saved["status"] == "BUDGET_EXHAUSTED"
    scanned = saved["scanned"]
    check_scanned(scanned, len(candidates(base, cell.regions)), 50000, budget)
    limit = scanned if budget else 50000
    if cell.target == 60 and cell.case_id.endswith("-t25"):
        assert (
            cell.instance is not None and cell.reference is not None and cell.alternate is not None
        )
        case = Case(
            case_id=f"{cell.case_id}-{level}",
            experiment="e2",
            scale=cell.scale.lower(),
            seed=cell.seed,
            repeat=0,
            factor="method",
            factor_value="default",
            severity=level,
            slot_minutes=cell.instance.axis.slot_minutes,
            instance=cell.instance,
            base=base,
            events=[],
            context=None,
            params=ReplanParams(seed=cell.seed, total_budget_s=10, num_workers=8),
            metadata={},
        )
        raw = certify_event(case, cell.regions, [cell.reference, cell.alternate], level, limit)
        result = {
            k: (v.model_dump(mode="json") if hasattr(v, "model_dump") else v)
            for k, v in raw.items()
        }
    else:
        result = replay_event(cell, base, level, limit)
    if budget:
        if result["status"] in {"certified", "ACCEPTED"}:
            raise ValueError("budget hides accepted witness")
        result["status"] = "BUDGET_EXHAUSTED"
    return result


def event_now(
    instance_data: dict[str, Any],
    baseline_data: dict[str, Any],
    event_data: dict[str, Any],
    case_id: str,
    level: str,
    scale: str,
    seed: int,
) -> int:
    """Derive the event clock by rebuilding the certified event context."""
    from scheduler_core.models import Instance

    instance = Instance.model_validate(instance_data)
    base = Plan.model_validate(baseline_data)
    event = DeviceOutage.model_validate(event_data)
    pre = Case(
        case_id=case_id,
        experiment="e2",
        scale=scale.lower(),
        seed=seed,
        repeat=0,
        factor="method",
        factor_value="default",
        severity=level,
        slot_minutes=instance.axis.slot_minutes,
        instance=instance,
        base=base,
        events=[],
        context=None,
        params=ReplanParams(seed=seed, total_budget_s=10, num_workers=8),
        metadata={},
    )
    post = _post(pre, event)
    if post.context is None or post.context.snapshot is None:
        raise ValueError("event has no execution snapshot")
    if post.context.snapshot.as_of != post.instance.now:
        raise ValueError("event clock differs from snapshot")
    return post.context.snapshot.as_of
