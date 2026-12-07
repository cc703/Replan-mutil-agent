"""Exercise the generated E2 and paired E5 inputs against existing solvers."""

from pathlib import Path

from scheduler_core.models import DeviceOutage
from simulator.log import content_hash

from experiments.cases import build_cases
from experiments.config import load_config
from experiments.contracts import input_hash
from experiments.methods import execute_method
from experiments.run import matrix_size

_CONFIGS = Path(__file__).resolve().parents[2] / "experiments" / "configs" / "experiments"


def test_paired_inputs_use_solver_safe_weight_precision() -> None:
    config = load_config(_CONFIGS / "smoke-e1-e2.yaml")
    cases = build_cases(config)
    initial, replan = next(cases), next(cases)
    assert initial.case_id in replan.case_id
    assert (
        initial.metadata["generator_instance_sha256"]
        == replan.metadata["generator_instance_sha256"]
    )
    assert replan.metadata["objective_weight_decimals"] == 3
    assert all(task.weight == round(task.weight, 3) for task in replan.instance.tasks)
    assert replan.context is not None and len(replan.events) == 1
    event = replan.events[0]
    assert isinstance(event, DeviceOutage)
    assert any(
        window.kind == "FAULT" and window.start == event.start for window in replan.instance.blocked
    )
    assert execute_method(replan, "b2", config).plan is not None


def test_e5_grids_share_physical_source_and_use_distinct_inputs() -> None:
    config = load_config(_CONFIGS / "smoke-e1-e5.yaml")
    config = config.model_copy(update={"experiments": ["e5"], "seeds": [22]})
    points = [case for case in build_cases(config) if case.factor == "slot_minutes"]
    assert [case.slot_minutes for case in points] == [5, 10]
    fine, coarse = points
    assert fine.failure is None and coarse.failure is None
    assert fine.case_id == coarse.case_id
    assert fine.metadata["physical_sha256"] == coarse.metadata["physical_sha256"]
    assert content_hash(fine.events) != content_hash(coarse.events)
    assert input_hash(fine) != input_hash(coarse)
    assert coarse.base is not None and fine.base is not None
    assert coarse.base.assignments != fine.base.assignments


def test_research_matrix_counts_without_solving() -> None:
    config = load_config(_CONFIGS / "research.yaml")
    assert len(config.seeds) == 30
    assert matrix_size(config) == {"e1": 2430, "e2": 7290, "e3": 7290, "e4": 7290, "e5": 87480}
