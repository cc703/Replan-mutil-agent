from datetime import datetime, timezone

from scheduler_core.models import BlockedWindow, Device, Instance, Plan, Assignment, SetupRule, Task
from scheduler_core.axis import TimeAxis
from experiments.calibration.occupancy import (
    open_device_capacity,
    processing_work,
    minimum_device_occupancy,
    plan_device_occupancy,
)


def sample() -> Instance:
    return Instance(
        axis=TimeAxis(t0=datetime(2020, 1, 1, tzinfo=timezone.utc), horizon_slots=10),
        devices=[Device(id="d", type="x", capacity=2)],
        tasks=[
            Task(
                id="t", experiment_id="e", type="x", duration=2, compatible_devices=["d"], demand=2
            )
        ],
        blocked=[
            BlockedWindow(device_id="d", kind="CLOSED", start=1, end=4),
            BlockedWindow(device_id="d", kind="FAULT", start=3, end=6),
        ],
        setups=[
            SetupRule(device_id="d", task_type="x", slots=1),
            SetupRule(device_id="d", task_type="x", slots=2),
        ],
    )


def test_occupancy() -> None:
    inst = sample()
    assert open_device_capacity(inst) == {"d": 10}
    assert processing_work(inst) == 4
    assert minimum_device_occupancy(inst) == 8
    plan = Plan(id="p", assignments={"t": Assignment(task_id="t", device_id="d", start=8, end=10)})
    assert plan_device_occupancy(inst, plan) == 8
