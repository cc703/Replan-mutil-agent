from datetime import datetime, timezone

import pytest

from experiments.calibration.s0_calendar import (
    CapacityTargetError,
    calibrated_calendar,
    source_calendar,
    target_capacity,
)
from scheduler_core.axis import TimeAxis
from scheduler_core.generate import generate_instance
from scheduler_core.models import Assignment, BlockedWindow, Device, Instance, Plan, SetupRule, Task


def test_source_periodic_calendar_does_not_resample_maintenance() -> None:
    source = generate_instance("L", 0.6, 0.25, 0)
    assert source.axis.horizon_slots < 144
    assert not any(window.kind == "CLOSED" for window in source.blocked)
    calendar, closed = source_calendar(source, 0, 460)
    assert "d01" in closed and len(closed) == 8
    assert {(w.device_id, w.start, w.end) for w in calendar if w.kind == "CLOSED"} == {
        (device, start, end) for device in closed for start, end in ((144, 288), (432, 460))
    }
    assert [w for w in calendar if w.kind == "MAINT"] == source.blocked


def test_controlled_open_slots_deduplicate_witnesses_and_donor_closures() -> None:
    source = Instance(
        axis=TimeAxis(t0=datetime(2026, 1, 5, tzinfo=timezone.utc), horizon_slots=14),
        devices=[Device(id="d01", type="t"), Device(id="d02", type="t")],
        tasks=[
            Task(id="a", experiment_id="e", type="t", duration=2, compatible_devices=["d01"]),
            Task(id="b", experiment_id="e", type="t", duration=2, compatible_devices=["d02"]),
        ],
        blocked=[
            BlockedWindow(device_id="d01", kind="CLOSED", start=4, end=6),
            BlockedWindow(device_id="d02", kind="CLOSED", start=1, end=4),
            BlockedWindow(device_id="d02", kind="MAINT", start=0, end=2),
        ],
        setups=[SetupRule(device_id="d01", task_type="t", slots=1)],
    )
    tail = Assignment(task_id="b", device_id="d02", start=10, end=12)
    reference = Plan(
        id="ref",
        assignments={"a": Assignment(task_id="a", device_id="d01", start=2, end=4), "b": tail},
    )
    alternate = Plan(
        id="alt",
        assignments={"a": Assignment(task_id="a", device_id="d01", start=8, end=10), "b": tail},
    )
    calendar = calibrated_calendar(source, reference, alternate, 11)
    assert calendar[:3] == source.blocked
    open_slots = {
        device.id: {
            slot
            for slot in range(14)
            if not any(w.device_id == device.id and w.start <= slot < w.end for w in calendar)
        }
        for device in source.devices
    }
    assert open_slots == {"d01": {1, 2, 3, 7, 8, 9}, "d02": {4, 5, 6, 10, 11}}
    with pytest.raises(CapacityTargetError, match="witness reservations"):
        calibrated_calendar(source, reference, alternate, 7)


def test_target_capacity_uses_exact_processing_fraction() -> None:
    assert [target_capacity(work) for work in (150, 480, 1200)] == [250, 800, 2000]
    assert target_capacity(1) == 2
