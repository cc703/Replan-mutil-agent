from pathlib import Path

import pytest

from experiments.calibration.s0_config import case_id, parse_config, preregistered

CONFIG = Path(__file__).resolve().parents[3] / "experiments/configs/calibration/s0_v1.yaml"


def test_frozen_s0_order() -> None:
    keys = preregistered(parse_config(CONFIG.read_bytes()))
    assert keys[0] == ("R0", "S", 0)
    assert keys[-1] == ("R3", "L", 2)
    assert len({case_id(scale, seed, grade) for grade, scale, seed in keys}) == 36


@pytest.mark.parametrize(
    ("original", "replacement"),
    [(b"0.60", b"0.80"), (b"[0, 1, 2]", b"[0, 1, 3]"), (b"workers: 8", b"workers: 1")],
)
def test_reject_changes_to_frozen_settings(original: bytes, replacement: bytes) -> None:
    changed = CONFIG.read_bytes().replace(original, replacement)
    with pytest.raises(ValueError, match="preregistered"):
        parse_config(changed)
