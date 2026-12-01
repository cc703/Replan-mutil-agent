"""The frozen inputs for the 60 percent resource calibration."""

from itertools import product
from pathlib import Path
from typing import Literal

import yaml
from pydantic import model_validator

from experiments.contracts import Model

FAMILY = "controlled_overlay_v1"


class S0Config(Model):
    """Use the preregistered S0 case order and budgets."""

    schema_version: Literal[1]
    scales: list[Literal["S", "M", "L"]]
    seeds: list[int]
    gradients: list[Literal["R0", "R1", "R2", "R3"]]
    target_processing: float
    tolerance: float
    tightness: float
    offset_attempts: int
    candidate_limit: int
    solver_seconds: int
    workers: int
    max_wall_minutes: int

    @model_validator(mode="after")
    def require_preregistered_settings(self) -> "S0Config":
        if (
            self.scales != ["S", "M", "L"]
            or self.seeds != [0, 1, 2]
            or self.gradients != ["R0", "R1", "R2", "R3"]
            or (self.target_processing, self.tolerance, self.tightness) != (0.6, 0.01, 0.25)
            or (self.offset_attempts, self.candidate_limit) != (16, 50_000)
            or (self.solver_seconds, self.workers, self.max_wall_minutes) != (10, 8, 60)
        ):
            raise ValueError("configuration differs from the preregistered S0 study")
        return self


def parse_config(source: bytes) -> S0Config:
    """Validate the same YAML bytes that will be stored with the run."""
    try:
        values = yaml.safe_load(source)
    except yaml.YAMLError as error:
        raise ValueError("invalid S0 YAML configuration") from error
    return S0Config.model_validate(values)


def load_config(path: Path) -> S0Config:
    """Load the frozen S0 configuration."""
    return parse_config(path.read_bytes())


def preregistered(config: S0Config) -> tuple[tuple[str, str, int], ...]:
    """Return all (gradient, scale, seed) cases in execution order."""
    return tuple(product(config.gradients, config.scales, config.seeds))


def case_id(scale: str, seed: int, gradient: str) -> str:
    """Return the registered identity shared across S0 run stages."""
    return f"{FAMILY}-{gradient.lower()}-{scale.lower()}-{seed}"
