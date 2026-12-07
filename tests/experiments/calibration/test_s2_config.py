"""Preregistration identity checks."""

from experiments.calibration.s2_config import cell_id, preregistered


def test_scope_is_complete_and_unique() -> None:
    scope = preregistered()
    assert len(scope) == 36
    assert len({cell_id(*item) for item in scope}) == 36
