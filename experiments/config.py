"""Validated YAML configuration for experiment runs."""

from pathlib import Path
from typing import Literal
import yaml
from pydantic import Field, field_validator, model_validator
from scheduler_core.models import ReplanParams
from simulator.scenarios import Scenario
from .contracts import Model
from .feasible_contracts import BaselineSettings


class OnlineConfig(Model):
    authorized: bool = False
    max_cost: float = Field(default=0, ge=0)
    currency: str = "USD"
    input_price_per_million: float | None = Field(default=None, ge=0)
    output_price_per_million: float | None = Field(default=None, ge=0)
    pricing_source: str | None = None
    max_calls: int = Field(default=0, ge=0)
    max_tokens: int = Field(default=2048, gt=0)
    sample_seeds: list[int] = Field(default_factory=list)
    input_token_upper_bound: int | None = Field(default=None, gt=0)
    input_token_bound_source: str | None = None


class E5Config(Model):
    beta_alpha: list[float] = Field(default_factory=lambda: [0.5, 1.0, 2.0])
    window_slots: list[int] = Field(default_factory=lambda: [24, 48, 96])
    total_budget_s: list[float] = Field(default_factory=lambda: [5.0, 10.0, 20.0])
    slot_minutes: list[int] = Field(default_factory=lambda: [5, 10])


class ExperimentConfig(Model):
    schema_version: Literal[1] = 1
    name: str
    mode: Literal["smoke", "research"]
    experiments: list[Literal["e1", "e2", "e3", "e4", "e5"]]
    scales: list[Literal["s", "m", "l"]]
    utilizations: list[float]
    deadline_tightness: list[float]
    severities: list[Literal["light", "medium", "heavy"]]
    seeds: list[int]
    repeats: int = Field(gt=0)
    methods: dict[str, list[str]]
    solver: ReplanParams = Field(default_factory=ReplanParams)
    online_enabled: bool = False
    bootstrap_samples: int = Field(default=1000, gt=0)
    statistics_seed: int = 0
    e5: E5Config = Field(default_factory=E5Config)
    baseline: BaselineSettings = Field(default_factory=BaselineSettings)
    scenario: Scenario = Field(default_factory=Scenario)
    online: OnlineConfig = Field(default_factory=OnlineConfig)
    event_search_limit: int = Field(default=100, gt=0)
    objective_weight_decimals: int = Field(default=3, ge=0, le=6)

    @field_validator("scenario", mode="before")
    @classmethod
    def parse_scenario(cls, value: object) -> object:
        if isinstance(value, dict) and isinstance(value.get("urgent_task_range"), list):
            return {**value, "urgent_task_range": tuple(value["urgent_task_range"])}
        return value

    @model_validator(mode="after")
    def check_matrix(self) -> "ExperimentConfig":
        for items in (
            self.experiments,
            self.scales,
            self.utilizations,
            self.deadline_tightness,
            self.severities,
            self.seeds,
            *self.e5.model_dump().values(),
        ):
            if not items or len(set(items)) != len(items):
                raise ValueError("matrix axes must be nonempty and have unique entries")
        if any(not 0.05 <= value <= 1 for value in self.utilizations):
            raise ValueError("utilization must be in [0.05,1]")
        if any(not 0 <= value <= 1 for value in self.deadline_tightness):
            raise ValueError("deadline tightness must be in [0,1]")
        if any(not 0 <= seed < 2**31 for seed in self.seeds) or self.statistics_seed < 0:
            raise ValueError("seed outside the supported interval")
        if any(v < 0 for v in self.e5.beta_alpha + self.e5.window_slots) or any(
            v <= 0 for v in self.e5.total_budget_s + self.e5.slot_minutes
        ):
            raise ValueError("invalid sensitivity value")
        if self.mode == "research" and len(self.seeds) < 30:
            raise ValueError("research configuration requires at least 30 distinct seeds")
        baselines = {"b1a", "b1b", "b1c"}
        replanners = {"b2", "b3", "m"}
        allowed = {
            "e1": {"cp_sat", "edd", *baselines},
            "e2": replanners | baselines,
            "e3": replanners,
            "e4": {"m", "no_stability", "no_expansion", "no_impact", "lexicographic"},
            "e5": {"m"},
        }
        if set(self.methods) != set(self.experiments):
            raise ValueError("define a method list for each selected experiment")
        for experiment, methods in self.methods.items():
            if (
                not methods
                or len(set(methods)) != len(methods)
                or set(methods) - allowed[experiment]
            ):
                raise ValueError(f"invalid methods for {experiment}")
        if not set(self.online.sample_seeds).issubset(self.seeds):
            raise ValueError("online sample seeds must be part of the matrix")
        return self


def parse_config(source: bytes) -> ExperimentConfig:
    """Validate the same configuration bytes that the run will preserve."""
    try:
        values = yaml.safe_load(source)
    except yaml.YAMLError as error:
        raise ValueError("invalid YAML configuration") from error
    return ExperimentConfig.model_validate(values)


def load_config(path: Path) -> ExperimentConfig:
    """Load and validate a YAML experiment configuration."""
    return parse_config(path.read_bytes())
