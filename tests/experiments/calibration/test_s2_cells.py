"""Deadline multiplier arithmetic boundaries."""

from fractions import Fraction
from datetime import datetime, timezone

from experiments.calibration.s2_cells import transform
from scheduler_core.axis import TimeAxis
from scheduler_core.models import Assignment, Device, Instance, Plan, Task


def test_exact_multiplier_ceiling() -> None:
    for tightness, expected in (
        (Fraction(1, 4), 10),
        (Fraction(1, 2), 8),
        (Fraction(3, 4), 6),
        (Fraction(1), 3),
    ):
        offset = (1 + 3 * (1 - tightness)) * 3
        assert -(-offset.numerator // offset.denominator) == expected


def test_transform_uses_each_release_without_mutation() -> None:
    instance = Instance(
        axis=TimeAxis(t0=datetime(2020, 1, 1, tzinfo=timezone.utc), horizon_slots=100),
        devices=[Device(id="d", type="x", capacity=1)],
        tasks=[
            Task(
                id="a",
                experiment_id="e",
                type="x",
                duration=3,
                release=0,
                deadline=50,
                compatible_devices=["d"],
            ),
            Task(
                id="b",
                experiment_id="e",
                type="x",
                duration=3,
                release=7,
                deadline=50,
                compatible_devices=["d"],
            ),
        ],
    )
    reference = Plan(
        id="r",
        assignments={
            "a": Assignment(task_id="a", device_id="d", start=0, end=3),
            "b": Assignment(task_id="b", device_id="d", start=7, end=10),
        },
    )
    original = instance.model_dump()
    results = [
        transform(instance, reference, t)[0]
        for t in (Fraction(1, 4), Fraction(1, 2), Fraction(3, 4), Fraction(1))
    ]
    assert [[t.deadline for t in result.tasks] for result in results] == [
        [10, 17],
        [8, 15],
        [6, 13],
        [3, 10],
    ]
    assert instance.model_dump() == original
