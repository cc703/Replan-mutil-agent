"""Event certification wrappers that preserve the old 60-percent rule."""

from datetime import datetime
from typing import Any
from experiments.calibration.s0_events import certify_event
from experiments.calibration.s1_classify import replay_event
from experiments.calibration.s1_records import S1Cell
from experiments.contracts import Case
from scheduler_core.models import Plan, ReplanParams


def certify(cell: S1Cell, base: Plan, severity: str, deadline: datetime) -> dict[str, Any]:
    """Use S0 certification for 60/25; S1/S2 replay for other cells."""
    assert cell.instance is not None and cell.reference is not None and cell.alternate is not None
    if cell.target != 60 or not cell.case_id.endswith("-t25"):
        return replay_event(cell, base, severity, 50_000, deadline)
    case = Case(
        case_id=f"{cell.case_id}-{severity}",
        experiment="e2",
        scale=cell.scale.lower(),
        seed=cell.seed,
        repeat=0,
        factor="method",
        factor_value="default",
        severity=severity,
        slot_minutes=cell.instance.axis.slot_minutes,
        instance=cell.instance,
        base=base,
        events=[],
        context=None,
        params=ReplanParams(seed=cell.seed, total_budget_s=10, num_workers=8),
        metadata={},
    )
    result = certify_event(
        case, cell.regions, [cell.reference, cell.alternate], severity, 50_000, deadline
    )
    return {
        k: (v.model_dump(mode="json") if hasattr(v, "model_dump") else v) for k, v in result.items()
    }
