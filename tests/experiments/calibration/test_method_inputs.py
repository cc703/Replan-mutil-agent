"""Tests for the frozen input export boundary."""

from pathlib import Path

import pytest
import yaml

from experiments.calibration import method_inputs, s1_audit


CONFIG = Path("experiments/configs/calibration/methods_v1.yaml")


def test_frozen_configuration_rejects_changed_method_or_budget() -> None:
    raw = CONFIG.read_bytes()
    method_inputs.check_config(raw)
    data = yaml.safe_load(raw)
    data["methods"]["e2"].append("b1a")
    with pytest.raises(ValueError, match="preregistration"):
        method_inputs.check_config(yaml.safe_dump(data).encode())
    data = yaml.safe_load(raw)
    data["repeats"] = 3
    with pytest.raises(ValueError, match="preregistration"):
        method_inputs.check_config(yaml.safe_dump(data).encode())


def test_source_audit_failure_cannot_create_input_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def reject(*args: object) -> None:
        raise ValueError("bad source hash")

    monkeypatch.setattr(s1_audit, "audit", reject)
    with pytest.raises(ValueError, match="bad source hash"):
        method_inputs.export(tmp_path, tmp_path / "s0", tmp_path / "s1", tmp_path / "s2", CONFIG)
    assert not (tmp_path / "runs").exists()
