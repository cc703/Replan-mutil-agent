import pytest

from experiments.calibration.s0_events import candidates, matches
from scheduler_core.models import Assignment, Plan


def test_exact_severity_boundaries() -> None:
    assert not any(matches(level, 0, 100) for level in ("light", "medium", "heavy"))
    assert matches("light", 9, 100)
    assert matches("medium", 10, 100)
    assert matches("medium", 30, 100)
    assert matches("heavy", 31, 100)


def test_candidates_include_full_region_and_are_ordered() -> None:
    plan = Plan(id="p", assignments={"t": Assignment(task_id="t", device_id="d01", start=3, end=5)})
    events = candidates(plan, [{"device_id": "d01", "start": 2, "end": 6}])
    windows = [(e.device_id, e.start, e.end) for e in events]
    assert ("d01", 2, 6) in windows
    assert windows == sorted(windows, key=lambda x: (x[2] - x[1], *x))
    assert len(windows) == len(set(windows))


def test_witness_binds_actual_parent(monkeypatch: pytest.MonkeyPatch) -> None:
    from datetime import datetime, timezone
    from typing import Any
    from experiments.calibration import s0_events
    from experiments.contracts import Case
    from scheduler_core.axis import TimeAxis
    from scheduler_core.models import Device, Instance, ReplanParams, Task
    from scheduler_core.validate import validate

    inst = Instance(
        axis=TimeAxis(t0=datetime(2020, 1, 1, tzinfo=timezone.utc), horizon_slots=10),
        devices=[Device(id="d01", type="x", capacity=1)],
        tasks=[Task(id="t", experiment_id="e", type="x", duration=2, compatible_devices=["d01"])],
    )
    base = Plan(
        id="actual", assignments={"t": Assignment(task_id="t", device_id="d01", start=3, end=5)}
    )
    witness = base.model_copy(update={"id": "witness"})
    case = Case(
        case_id="c",
        experiment="e2",
        scale="s",
        seed=0,
        repeat=0,
        factor="method",
        factor_value="default",
        severity="heavy",
        slot_minutes=5,
        instance=inst,
        base=base,
        events=[],
        context=None,
        params=ReplanParams(),
    )
    monkeypatch.setattr(s0_events, "_post", lambda c, event: c)

    def check(instance: Instance, plan: Plan, **kwargs: Any) -> Any:
        assert plan.parent_id == "actual"
        return validate(instance, plan)

    monkeypatch.setattr(s0_events, "validate", check)
    result = s0_events.certify_event(
        case, [{"device_id": "d01", "start": 2, "end": 6}], [witness], "heavy", 100
    )
    assert result["witness"].parent_id == "actual"
    assert witness.parent_id is None
