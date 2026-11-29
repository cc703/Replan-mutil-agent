"""Test the rolling executor against the real simulator and replay gate."""

from pathlib import Path

from scheduler_core.models import DeviceOutage, Instance, ReplanParams
from scheduler_core.replan import replan
from scheduler_core.solve_initial import solve_initial_detailed
from simulator.log import Injected, ReplanResultRecord, parse_log
from simulator.replay import replay
from simulator.scenarios import Scenario

from experiments.config import ExperimentConfig
from experiments.contracts import Case, MethodResult
from experiments.rolling import run_rolling

_FIXTURE = Path(__file__).resolve().parents[2] / "data" / "fixtures" / "mini.json"


def _inputs() -> tuple[Case, ExperimentConfig]:
    instance = Instance.model_validate_json(_FIXTURE.read_bytes())
    base = solve_initial_detailed(instance, time_limit_s=3, num_workers=1).plan
    assert base is not None
    first = min(base.assignments.values(), key=lambda item: (item.start, item.task_id))
    params = ReplanParams(total_budget_s=3, num_workers=1)
    return (
        Case(
            case_id="e3-mini",
            experiment="e3",
            scale="s",
            seed=0,
            repeat=0,
            factor="",
            factor_value="",
            severity="light",
            slot_minutes=5,
            instance=instance,
            base=base,
            events=[
                DeviceOutage(
                    type="DEVICE_OUTAGE",
                    device_id=first.device_id,
                    start=first.start,
                    end=first.end + 3,
                )
            ],
            context=None,
            params=params,
        ),
        ExperimentConfig(
            name="test-rolling",
            mode="smoke",
            experiments=["e3"],
            scales=["s"],
            utilizations=[0.8],
            deadline_tightness=[0.5],
            severities=["light"],
            seeds=[0],
            repeats=1,
            methods={"e3": ["b2", "m"]},
            scenario=Scenario(duration_sigma=0, duration_factor_min=1, duration_factor_max=1),
            solver=params,
        ),
    )


def test_real_adoption_keeps_paired_exogenous_events_and_replay() -> None:
    case, config = _inputs()
    original = case.model_dump(mode="python")

    def execute(step: Case, method: str, _config: ExperimentConfig) -> MethodResult:
        assert step.base is not None
        assert step.context is not None and step.context.snapshot is not None
        assert step.context.snapshot.plan_id == step.base.id
        assert step.context.snapshot.as_of == step.instance.now
        assert any(window.kind == "FAULT" for window in step.instance.blocked)
        solved = replan(
            step.instance,
            step.base,
            step.events,
            step.params,
            context=step.context,
            post_applied=True,
            full=method == "b2",
        )
        return MethodResult(
            status="ok" if solved.candidates else "no_plan",
            plan=solved.candidates[0].plan if solved.candidates else None,
        )

    outcomes = [run_rolling(case, method, config, execute=execute) for method in ("b2", "m")]
    assert outcomes[0].extras["external_sha256"] == outcomes[1].extras["external_sha256"]
    for outcome in outcomes:
        assert outcome.status == "ok"
        assert outcome.extras["validation_passed"] is True
        assert outcome.extras["replan_attempts"] == 1
        log_text = outcome.extras["simulation_log"]
        assert isinstance(log_text, str)
        log = log_text.encode()
        records = parse_log(log)
        assert sum(isinstance(record, Injected) for record in records) == len(case.events)
        assert any(
            isinstance(record, ReplanResultRecord) and record.result == "adopted"
            for record in records
        )
        assert replay(log).log == log
        metrics = outcome.extras["rolling_metrics"]
        assert isinstance(metrics, dict)
        assert outcome.plan is not None and case.base is not None
        expected = sum(
            old.start != outcome.plan.assignments[task_id].start
            for task_id, old in case.base.assignments.items()
            if task_id in outcome.plan.assignments
        )
        assert expected > 0
        assert metrics["cumulative_moved"] == expected
    assert case.model_dump(mode="python") == original


def test_rejected_proposal_does_not_count_as_adoption() -> None:
    case, config = _inputs()

    def invalid(step: Case, _method: str, _config: ExperimentConfig) -> MethodResult:
        assert step.base is not None
        candidate = step.base.model_copy(update={"id": "bad", "parent_id": "different"})
        return MethodResult(status="ok", plan=candidate)

    outcome = run_rolling(case, "m", config, execute=invalid)
    assert outcome.status == "invalid"
    assert outcome.extras["validation_passed"] is False
    log_text = outcome.extras["simulation_log"]
    assert isinstance(log_text, str)
    results = [
        record for record in parse_log(log_text.encode()) if isinstance(record, ReplanResultRecord)
    ]
    assert len(results) >= config.scenario.max_consecutive_failures
    assert all(record.result == "rejected" for record in results)
    assert outcome.extras["replan_attempts"] == len(results)
    metrics = outcome.extras["rolling_metrics"]
    assert isinstance(metrics, dict)
    assert metrics["cumulative_moved"] == 0
    assert metrics["average_moved_per_adoption"] is None
