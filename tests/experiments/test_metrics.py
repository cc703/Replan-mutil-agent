from datetime import datetime, timezone
from scheduler_core.axis import TimeAxis
from scheduler_core.models import Assignment, Device, Instance, Plan, ReplanParams, Task
from experiments.contracts import Case, MethodResult
from experiments.metrics import measure


def test_weighted_tardiness_and_missing_plan() -> None:
    task = Task(
        id="t",
        experiment_id="x",
        type="a",
        duration=2,
        deadline=2,
        weight=3,
        compatible_devices=["d"],
    )
    inst = Instance(
        axis=TimeAxis(t0=datetime(2026, 1, 1, tzinfo=timezone.utc), horizon_slots=20),
        devices=[Device(id="d", type="a")],
        tasks=[task],
    )
    case = Case(
        case_id="c",
        experiment="e1",
        scale="s",
        seed=1,
        repeat=0,
        factor="method",
        factor_value="default",
        severity="none",
        slot_minutes=5,
        instance=inst,
        base=None,
        events=[],
        context=None,
        params=ReplanParams(),
    )
    plan = Plan(id="p", assignments={"t": Assignment(task_id="t", device_id="d", start=2, end=4)})
    row = measure(case, "m", MethodResult(status="ok", plan=plan))
    assert row.valid is False and row.violations == 1 and row.tardiness == 6
    import json

    assert json.loads(row.extra_json)["makespan_slots"] == 4
    missing = measure(case, "m", MethodResult(status="no_plan", plan=None))
    assert (
        not missing.generated
        and missing.valid is None
        and missing.violations is None
        and missing.tardiness is None
    )
