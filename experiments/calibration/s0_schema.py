"""Data contract for preregistered S0 calibration cases."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from scheduler_core.models import Instance, Plan


class S0CaseRecord(BaseModel):
    """One case and its evidence; failed constructions retain their identity."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    case_id: str
    family: str
    gradient: str
    scale: str
    seed: int
    status: str
    reason: str | None = None
    instance: Instance | None = None
    source_instance_sha256: str
    instance_sha256: str | None = None
    reference: Plan | None = None
    alternate: Plan | None = None
    regions: list[dict[str, Any]] = Field(default_factory=list)
    provenance: dict[str, Any] = Field(default_factory=dict)
    metrics: dict[str, Any] = Field(default_factory=dict)
    validation: dict[str, Any] = Field(default_factory=dict)
    attempts: list[dict[str, Any]] = Field(default_factory=list)
