"""Independent small enumeration for exact lexicographic coefficient dominance."""

from itertools import product
from pathlib import Path
from typing import Any

import pytest
from scheduler_core.models import Instance, ReplanParams
from scheduler_core.replanning.objective import objective_coefficients
from experiments.ablations import lexicographic_params


def test_lexicographic_integer_objective_has_strict_priority_and_differs_from_weighted() -> None:
    path = Path(__file__).resolve().parents[2] / "data/fixtures/mini.json"
    inst = Instance.model_validate_json(path.read_bytes())
    inst.tasks = inst.tasks[:1]
    inst.precedences = []
    p = ReplanParams(alpha=1, beta_moved=2, beta_switched=5, beta_shift=0.1, gamma=5)
    lex = lexicographic_params(inst, p, 1)
    coeff, _ = objective_coefficients(
        lex.alpha,
        lex.beta_moved,
        lex.beta_switched,
        lex.beta_shift,
        lex.gamma,
        inst.axis.horizon_slots,
        [1.0],
        1,
    )
    # Enumerate small synthetic objective vectors; compare every ordered pair.
    vectors = list(product(range(2), range(2), range(2), range(3), range(3)))
    for a in vectors:
        for b in vectors:
            ta, tb = a[0], b[0]
            sa = coeff[1] * a[1] + coeff[2] * a[2] + coeff[3] * a[3]
            sb = coeff[1] * b[1] + coeff[2] * b[2] + coeff[3] * b[3]
            va = coeff[0] * ta + sa + coeff[4] * a[4]
            vb = coeff[0] * tb + sb + coeff[4] * b[4]
            if ta < tb or (ta == tb and sa < sb):
                assert va < vb
    # Weighted prefers one unit of tardiness over a device switch; lex does not.
    assert p.alpha < p.beta_switched
    assert coeff[0] > coeff[2]


def test_direct_impact_excludes_neighbor_and_successor_closure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from scheduler_core.impact import analyze_impact, neighborhoods
    from scheduler_core.models import Assignment, BlockedWindow, DeviceOutage, Plan
    from scheduler_core.validation_context import ExecutionSnapshot, ValidationContext
    from experiments.ablations import direct_impact
    from experiments.contracts import Case

    path = Path(__file__).resolve().parents[2] / "data/fixtures/mini.json"
    inst = Instance.model_validate_json(path.read_bytes())
    inst.devices = inst.devices[:1]
    for task in inst.tasks:
        task.compatible_devices = ["D1"]
    plan = Plan(
        id="base",
        assignments={
            "A": Assignment(task_id="A", device_id="D1", start=0, end=4),
            "B": Assignment(task_id="B", device_id="D1", start=4, end=8),
            "C": Assignment(task_id="C", device_id="D1", start=8, end=14),
            "D": Assignment(task_id="D", device_id="D1", start=14, end=20),
        },
    )
    event = DeviceOutage(device_id="D1", start=1, end=3)
    inst.blocked.append(BlockedWindow(device_id="D1", start=1, end=3, kind="FAULT"))
    context = ValidationContext(snapshot=ExecutionSnapshot(plan_id="base", as_of=0, base_as_of=0))
    case = Case(
        case_id="x",
        experiment="e4",
        scale="s",
        seed=0,
        repeat=0,
        factor="",
        factor_value="",
        severity="light",
        slot_minutes=5,
        instance=inst,
        base=plan,
        events=[event],
        context=context,
        params=ReplanParams(window_slots=10),
    )
    direct = direct_impact(case)
    expanded = analyze_impact(inst, plan, [event], 10, context=context)
    assert direct.affected == {"A"}
    assert expanded.affected == {"A", "B", "C", "D"}
    assert neighborhoods(inst, plan, direct, 10)[0] == {"A"}
    assert not neighborhoods(inst, plan, direct, 10)[0] & direct.frozen
    from experiments.ablations import solve_ablation

    for no_impact, lexicographic in ((True, False), (False, True)):
        result = solve_ablation(case, no_impact=no_impact, lexicographic=lexicographic)
        assert result.status == "ok"
        assert result.plan is not None
        assert result.extras["objective"] == ("lexicographic" if lexicographic else "weighted")
        assert result.level is not None
        assert result.extras["jobs_attempted"] == (case.params.max_level + 1) * len(
            case.params.weight_grid
        )

    # Both branches probe the same level-by-grid jobs and per-job budget as M.
    from scheduler_core.replanning import pool as pool_module
    from scheduler_core.replanning.model import ModelResult
    from experiments import ablations

    calls: list[tuple[float, float]] = []

    def fake_solver(*args: Any) -> ModelResult:
        calls.append((args[6].alpha, args[7]))
        return ModelResult(status="INFEASIBLE", assignments=None, objective=None, bound=None)

    monkeypatch.setattr(pool_module, "solve_neighborhood", fake_solver)
    monkeypatch.setattr(ablations, "solve_neighborhood", fake_solver)
    pool_module.replan_candidates(
        inst,
        plan,
        [event],
        case.params,
        context=context,
        post_applied=True,
        diagnose_on_infeasible=False,
    )
    baseline = calls[:]
    calls.clear()
    solve_ablation(case, no_impact=True)
    direct_calls = calls[:]
    calls.clear()
    solve_ablation(case, lexicographic=True)
    lex_calls = calls[:]
    expected_jobs = (case.params.max_level + 1) * len(case.params.weight_grid)
    assert len(baseline) == len(direct_calls) == len(lex_calls) == expected_jobs
    assert [x[0] for x in baseline] == [x[0] for x in direct_calls]
    assert all(abs(a[1] - b[1]) < 0.1 for a, b in zip(baseline, direct_calls, strict=True))
    assert all(abs(a[1] - b[1]) < 0.1 for a, b in zip(baseline, lex_calls, strict=True))


def test_lexicographic_rejects_unsafe_integer_range() -> None:
    path = Path(__file__).resolve().parents[2] / "data/fixtures/mini.json"
    inst = Instance.model_validate_json(path.read_bytes())
    params = ReplanParams(beta_moved=1e16, beta_switched=1e16, beta_shift=1e16)
    with pytest.raises(ValueError):
        lexicographic_params(inst, params, 1)
