"""Shared experiment result contracts."""

from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, JsonValue
from scheduler_core.models import Event, Instance, Plan, ReplanParams
from scheduler_core.validation_context import ValidationContext


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, strict=True)


Status = Literal["ok", "no_plan", "timeout", "invalid", "error", "skipped"]


class Case(Model):
    case_id: str
    experiment: str
    scale: str
    seed: int
    repeat: int
    factor: str
    factor_value: str
    severity: str
    slot_minutes: int
    instance: Instance
    base: Plan | None
    events: list[Event]
    context: ValidationContext | None
    params: ReplanParams
    failure: str | None = None
    metadata: dict[str, JsonValue] = Field(default_factory=dict)


class MethodResult(Model):
    status: Status
    plan: Plan | None
    solver_status: str | None = None
    level: int | None = None
    gap: float | None = None
    elapsed_s: float = 0
    reason: str | None = None
    extras: dict[str, JsonValue] = Field(default_factory=dict)


class ResultRow(Model):
    schema_version: Literal[1] = 1
    case_id: str
    experiment: str
    scale: str
    seed: int
    repeat: int
    factor: str
    factor_value: str
    severity: str
    slot_minutes: int
    method: str
    source: Literal["offline", "online", "stub"]
    status: Status
    solver_status: str | None = None
    reason: str | None = None
    input_sha256: str
    event_sha256: str
    elapsed_s: float | None = None
    generated: bool
    valid: bool | None = None
    violations: int | None = None
    tardiness: float | None = None
    moved: float | None = None
    switched: float | None = None
    mean_shift: float | None = None
    urgent_delay: float | None = None
    level: int | None = None
    gap: float | None = None
    extra_json: str = "{}"


def input_hash(case: Case) -> str:
    """Hash the semantic input, independent of case labels and wall time."""
    from simulator.log import content_hash

    base = case.base.assignments if case.base is not None else None
    return content_hash(
        {"instance": case.instance, "base": base, "context": case.context, "params": case.params}
    )


def event_hash(case: Case) -> str:
    """Hash the event sequence in its original order."""
    from simulator.log import content_hash

    return content_hash(case.events)
