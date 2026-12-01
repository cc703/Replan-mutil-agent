from datetime import datetime, timezone

from experiments.calibration.s1_bounds import calculate_bounds
from experiments.calibration.s1_classify import replay_event, unavailable_events
from experiments.calibration.s1_records import S1Cell
from scheduler_core.axis import TimeAxis
from scheduler_core.models import Assignment, Device, Instance, Plan, Task


def test_event_replay_binds_parent_and_preserves_witness() -> None:
    instance = Instance(
        axis=TimeAxis(t0=datetime(2020, 1, 1, tzinfo=timezone.utc), horizon_slots=10),
        devices=[Device(id="d01", type="x", capacity=1)],
        tasks=[Task(id="t", experiment_id="e", type="x", duration=3, compatible_devices=["d01"])],
    )
    base = Plan(
        id="actual", assignments={"t": Assignment(task_id="t", device_id="d01", start=3, end=6)}
    )
    witness = Plan(
        id="witness", assignments={"t": Assignment(task_id="t", device_id="d01", start=6, end=9)}
    )
    cell = S1Cell(
        case_id="s-0-u80",
        source_case_id="source",
        scale="S",
        seed=0,
        target=80,
        status="CONSTRUCTED",
        bounds=calculate_bounds(instance, 80, 1),
        instance=instance,
        reference=witness,
        alternate=witness,
        regions=[{"device_id": "d01", "start": 3, "end": 6}],
    )
    cell.bounds["class_bounds"]["heavy"]["proved"] = False
    result = replay_event(cell, base, "heavy", 100)
    assert result["status"] == "ACCEPTED"
    assert result["witness"]["parent_id"] == "actual"
    assert witness.parent_id is None


def test_unavailable_rows_do_not_claim_methods() -> None:
    rows = unavailable_events("NOT_APPLICABLE_INIT")
    assert set(rows) == {"light", "medium", "heavy"}
    assert all(row["methods_status"] == "NOT_RUN" and row["scanned"] == 0 for row in rows.values())
