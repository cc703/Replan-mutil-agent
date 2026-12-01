"""Preregistered 80 and 95 percent coverage inputs."""

from itertools import product
from pathlib import Path
from typing import Literal

import yaml
from pydantic import model_validator

from experiments.contracts import Model


class S1Config(Model):
    """Use one fixed cohort, capacity search order, and solver budget."""

    schema_version: Literal[1]
    scales: list[Literal["S", "M", "L"]]
    seeds: list[int]
    targets: list[int]
    tolerance_points: int
    tightness: float
    capacity_attempts: int
    candidate_limit: int
    solver_seconds: int
    workers: int
    max_wall_minutes: int

    @model_validator(mode="after")
    def check_registration(self) -> "S1Config":
        if (
            self.scales != ["S", "M", "L"]
            or self.seeds != [0, 1, 2]
            or self.targets != [80, 95]
            or (self.tolerance_points, self.tightness) != (1, 0.25)
            or (self.capacity_attempts, self.candidate_limit) != (6, 50_000)
            or (self.solver_seconds, self.workers, self.max_wall_minutes) != (10, 8, 180)
        ):
            raise ValueError("configuration differs from preregistered S1 coverage")
        return self


def parse_config(raw: bytes) -> S1Config:
    """Load the same YAML bytes that will be saved with a coverage run."""
    try:
        values = yaml.safe_load(raw)
    except yaml.YAMLError as error:
        raise ValueError("invalid S1 YAML configuration") from error
    return S1Config.model_validate(values)


def load_config(path: Path) -> S1Config:
    """Load the registered coverage configuration from disk."""
    return parse_config(path.read_bytes())


def preregistered(config: S1Config) -> tuple[tuple[str, int, int], ...]:
    """Return (scale, seed, target) for every cell in stable execution order."""
    return tuple(
        (scale, seed, target)
        for target, scale, seed in product(config.targets, config.scales, config.seeds)
    )


def cell_id(scale: str, seed: int, target: int) -> str:
    """Return the unique filename-safe identity for a coverage cell."""
    return f"{scale.lower()}-{seed}-u{target}"
