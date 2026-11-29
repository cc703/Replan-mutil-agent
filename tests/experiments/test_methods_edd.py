"""Focused behavioral tests of experiment method wrappers."""

from pathlib import Path
from typing import Any

import pytest
from experiments.config import ExperimentConfig
from scheduler_core.models import Instance, ReplanParams
from experiments.contracts import Case
from experiments.methods import initial_edd


def test_edd_uses_ready_order_and_validates_complete_plan() -> None:
    path = Path(__file__).resolve().parents[2] / "data/fixtures/mini.json"
    inst = Instance.model_validate_json(path.read_bytes())
    inst.devices = inst.devices[:1]
    for task in inst.tasks:
        task.compatible_devices = ["D1"]
    for task, deadline in zip(inst.tasks, (25, 14, 15, 30)):
        task.deadline = deadline
    case = Case(
        case_id="x",
        experiment="e1",
        scale="s",
        seed=1,
        repeat=0,
        factor="",
        factor_value="",
        severity="",
        slot_minutes=5,
        instance=inst,
        base=None,
        events=[],
        context=None,
        params=ReplanParams(total_budget_s=2, num_workers=1),
    )
    result = initial_edd(case)
    assert result.status == "ok" and result.plan is not None
    assignments = result.plan.assignments
    assert set(assignments) == {"A", "B", "C", "D"}
    assert assignments["C"].start < assignments["A"].start < assignments["B"].start
    assert case.instance.tasks[0].deadline == 25


def test_pool_disables_unrelated_infeasibility_diagnostics(monkeypatch: pytest.MonkeyPatch) -> None:
    from scheduler_core.models import Plan, ReplanResult
    from scheduler_core.validation_context import ExecutionSnapshot, ValidationContext
    from experiments import methods

    path = Path(__file__).resolve().parents[2] / "data/fixtures/mini.json"
    inst = Instance.model_validate_json(path.read_bytes())
    base = Plan(id="base", assignments={})
    ctx = ValidationContext(snapshot=ExecutionSnapshot(plan_id="base", as_of=0, base_as_of=0))
    case = Case(
        case_id="x",
        experiment="e2",
        scale="s",
        seed=0,
        repeat=0,
        factor="",
        factor_value="",
        severity="light",
        slot_minutes=5,
        instance=inst,
        base=base,
        events=[],
        context=ctx,
        params=ReplanParams(),
    )
    calls: list[tuple[tuple[Any, ...], dict[str, Any]]] = []

    def fake(*args: Any, **kwargs: Any) -> ReplanResult:
        calls.append((args, kwargs))
        return ReplanResult(status="INFEASIBLE")

    monkeypatch.setattr(methods, "replan_candidates", fake)
    config = ExperimentConfig(
        name="test",
        mode="smoke",
        experiments=["e4"],
        scales=["s"],
        utilizations=[0.8],
        deadline_tightness=[0.5],
        severities=["light"],
        seeds=[0],
        repeats=1,
        methods={"e4": ["m", "no_stability"]},
    )
    for method in ("m", "no_stability"):
        assert methods.execute_method(case, method, config).status == "no_plan"
    assert all(kwargs["diagnose_on_infeasible"] is False for _, kwargs in calls)
    assert calls[1][0][3].beta_moved == 0
    assert calls[1][0][3].beta_switched == 0
    assert calls[1][0][3].beta_shift == 0
    assert case.params.beta_moved != 0
