"""Reference construction tests independent of historical artifacts."""

import pytest

from experiments.calibration.construct import reconstruct
from experiments.calibration.s0_reference import reconstruct_r0, topological_order
from scheduler_core.generate import generate_instance
from simulator.log import content_hash


@pytest.mark.parametrize("scale", ["S", "M", "L"])
def test_seed_zero_matches_history(scale: str) -> None:
    assert reconstruct_r0(scale, 0) == reconstruct(scale)


@pytest.mark.parametrize("seed", [1, 2])
def test_new_seeds_are_deterministic(seed: int) -> None:
    first = reconstruct_r0("S", seed)
    assert content_hash(first) == content_hash(reconstruct_r0("S", seed))
    source = generate_instance("S", 0.6, 0.25, seed)
    order = topological_order(source)
    assert len(order) == len(set(order)) == len(source.tasks)
    positions = {tid: i for i, tid in enumerate(order)}
    assert all(positions[e.pred] < positions[e.succ] for e in source.precedences)
