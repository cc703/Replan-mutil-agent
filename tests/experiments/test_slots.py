"""E5 changes the scheduling grid while preserving the physical source."""

from pathlib import Path

import pytest

from scheduler_core.models import (
    BlockedWindow,
    DeviceOutage,
    Instance,
    Person,
    PersonBlockedWindow,
    SetupRule,
)

from experiments.slots import convert_event, convert_slots, rescale_window

_FIXTURE = Path(__file__).resolve().parents[2] / "data" / "fixtures" / "mini.json"


def test_slot_conversion_rounds_times_conservatively() -> None:
    original = Instance.model_validate_json(_FIXTURE.read_bytes())
    original.axis.horizon_slots = 41
    original.now = 1
    task = original.tasks[0]
    task.duration, task.release, task.deadline = 3, 1, 7
    device = original.devices[0]
    original.blocked = [BlockedWindow(device_id=device.id, kind="MAINT", start=3, end=7)]
    original.persons = [Person(id="p", blocked=[PersonBlockedWindow(start=5, end=9)])]
    original.setups = [SetupRule(device_id=device.id, task_type=task.type, slots=3)]
    source = original.model_dump()
    result = convert_slots(original, 10)
    assert original.model_dump() == source
    assert convert_slots(original, 5) == original
    assert convert_slots(original, 5) is not original
    assert result.axis.t0 == original.axis.t0
    assert result.axis.slot_minutes == 10 and result.axis.horizon_slots == 20
    assert result.now == 1
    assert (result.tasks[0].duration, result.tasks[0].release, result.tasks[0].deadline) == (
        2,
        1,
        3,
    )
    assert (result.blocked[0].start, result.blocked[0].end) == (1, 4)
    assert (result.persons[0].blocked[0].start, result.persons[0].blocked[0].end) == (2, 5)
    assert result.setups[0].slots == 2
    assert rescale_window(7, 5, 10) == 4


def test_empty_discrete_lag_and_outage_tail_are_explicit() -> None:
    instance = Instance.model_validate_json(_FIXTURE.read_bytes())
    edge = instance.precedences[0]
    edge.lag_min = edge.lag_max = 1
    with pytest.raises(ValueError, match="precedence lag"):
        convert_slots(instance, 10)

    event = DeviceOutage(type="DEVICE_OUTAGE", device_id="D1", start=3, end=7)
    rounded = convert_event(event, 5, 10)
    assert isinstance(rounded, DeviceOutage)
    assert (rounded.start, rounded.end) == (1, 4)
    with pytest.raises(ValueError, match="target horizon"):
        convert_event(event, 5, 10, target_horizon=1)
