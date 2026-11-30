"""Historical reconstruction is deterministic within the model contract."""

import pytest

from experiments.calibration.construct import reconstruct
from scheduler_core.validate import validate


@pytest.mark.parametrize("scale", ["S", "M", "L"])
def test_reconstruction_witnesses(scale: str) -> None:
    instance, reference, alternate = reconstruct(scale)
    assert validate(instance, reference).passed
    assert validate(instance, alternate).passed
    assert reconstruct(scale) == (instance, reference, alternate)
