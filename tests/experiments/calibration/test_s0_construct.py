"""Tests for all preregistered pure construction cells."""

from pathlib import Path

import pytest

from experiments.calibration.s0_config import load_config, preregistered
from experiments.calibration.s0_construct import build_s0_case
from scheduler_core.generate import generate_instance
from scheduler_core.validate import validate
from simulator.log import content_hash

CONFIG = load_config(Path("experiments/configs/calibration/s0_v1.yaml"))


@pytest.mark.parametrize("gradient,scale,seed", preregistered(CONFIG))
def test_cell_witnesses_and_resources(gradient: str, scale: str, seed: int) -> None:
    source = generate_instance(scale, 0.6, 0.25, seed)
    source_hash = content_hash(source)
    record = build_s0_case(scale, seed, gradient, CONFIG)
    assert content_hash(source) == source_hash == record.source_instance_sha256
    assert record.status == "ACCEPTED", record.reason
    inst, ref, alt = record.instance, record.reference, record.alternate
    assert inst is not None and ref is not None and alt is not None
    assert validate(inst, ref).passed and validate(inst, alt).passed
    assert (
        59 * record.metrics["C_net"]
        <= 100 * record.metrics["W_proc"]
        <= 61 * record.metrics["C_net"]
    )
    assert all(
        t.deadline == t.release + (13 * (ref.assignments[t.id].end - t.release) + 3) // 4
        for t in inst.tasks
    )
    assert len(record.regions) == 2
    assert inst.setups == (source.setups if gradient != "R0" else [])
    assert inst.persons == (source.persons if gradient == "R3" else [])
    original = {t.id: t for t in source.tasks}
    for task in inst.tasks:
        assert task.required_skills == (
            original[task.id].required_skills if gradient == "R3" else set()
        )
        assert task.requires_person == (
            original[task.id].requires_person if gradient == "R3" else False
        )


def test_construction_does_not_invoke_solver(monkeypatch: pytest.MonkeyPatch) -> None:
    import scheduler_core.solve_initial as initial

    def forbidden(*args: object, **kwargs: object) -> None:
        raise AssertionError("solver invoked")

    monkeypatch.setattr(initial, "solve_initial_detailed", forbidden)
    assert build_s0_case("S", 0, "R3", CONFIG).status == "ACCEPTED"
