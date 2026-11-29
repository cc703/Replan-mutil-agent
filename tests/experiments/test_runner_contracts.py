import pytest
from pydantic import ValidationError
from experiments.config import ExperimentConfig
from experiments.contracts import MethodResult


def test_config_roundtrip_and_extra_rejected() -> None:
    config = ExperimentConfig(
        name="smoke",
        mode="smoke",
        experiments=["e1"],
        scales=["s"],
        utilizations=[0.6],
        deadline_tightness=[0.5],
        severities=["light"],
        seeds=[1],
        repeats=1,
        methods={"e1": ["cp_sat"]},
    )
    assert ExperimentConfig.model_validate_json(config.model_dump_json()) == config
    with pytest.raises(ValidationError):
        ExperimentConfig.model_validate({**config.model_dump(), "unexpected": 1})


def test_result_rejects_nonfinite_gap() -> None:
    with pytest.raises(ValidationError):
        MethodResult(status="ok", plan=None, gap=float("nan"))
