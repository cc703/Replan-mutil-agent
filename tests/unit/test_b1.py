from datetime import datetime, timezone

from scheduler_core.axis import TimeAxis
from scheduler_core.baselines.b1_llm import b1_detailed, b1_llm_replan
from scheduler_core.models import Device, Instance, Plan, Task


def test_feedback_is_bounded_and_invalid_plan_is_retained() -> None:
    instance = Instance(
        axis=TimeAxis(t0=datetime(2026, 1, 1, tzinfo=timezone.utc), horizon_slots=10),
        devices=[Device(id="d", type="x")],
        tasks=[Task(id="t", experiment_id="e", type="x", duration=1, compatible_devices=["d"])],
    )
    base = Plan(id="base", assignments={})
    requests: list[dict[str, object]] = []

    def callback(request: dict[str, object], timeout: float) -> str:
        assert timeout > 0
        requests.append(request)
        return Plan(id="invalid", assignments={}).model_dump_json()

    result = b1_detailed(instance, base, [], callback, feedback_rounds=2)
    assert len(requests) == 3
    assert requests[1]["feedback"]
    assert result.plan is not None and not result.valid and result.reason == "invalid"
    assert b1_llm_replan(instance, base, [], callback) is None


def test_parse_failure_does_not_become_a_plan() -> None:
    instance = Instance(
        axis=TimeAxis(t0=datetime(2026, 1, 1, tzinfo=timezone.utc), horizon_slots=10),
        devices=[],
        tasks=[],
    )
    result = b1_detailed(instance, Plan(id="p", assignments={}), [], lambda r, t: "bad")
    assert result.reason == "parse_error" and result.plan is None
