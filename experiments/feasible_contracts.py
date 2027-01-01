"""Contracts for deterministic constructive research baselines."""

import hashlib
import json
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator
from scheduler_core.models import DeviceOutage, Instance, Plan


class BaselineSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    strategy: Literal["natural", "constructive_v1"] = "natural"
    max_attempts: Annotated[int, Field(strict=True, gt=0)] = 20
    utilization_tolerance: Annotated[
        float, Field(strict=True, ge=0, le=0.05, allow_inf_nan=False)
    ] = 0.01
    alignment_minutes: Annotated[int, Field(strict=True, gt=0, multiple_of=5)] = 10
    catalog_path: str | None = None


class BaselineResult(BaseModel):
    instance: Instance | None
    base: Plan | None
    metadata: dict[str, JsonValue]
    rejections: list[dict[str, JsonValue]]
    failure: str | None

    @model_validator(mode="after")
    def consistent(self) -> "BaselineResult":
        if (self.instance is None) != (self.base is None):
            raise ValueError("instance and base must be present together")
        if (self.instance is None) != (self.failure is not None):
            raise ValueError("failure must describe an absent baseline")
        return self


class EventBundle(BaseModel):
    anchor: DeviceOutage | None
    sequence: list[DeviceOutage]
    metadata: dict[str, JsonValue]
    failure: str | None


def fingerprint(
    scale: str,
    utilization: float,
    tightness: float,
    seed: int,
    settings: BaselineSettings,
    decimals: int,
    event_search_limit: int,
) -> dict[str, Any]:
    """Canonical generating inputs; paths and execution policy are excluded."""
    return {
        "version": "constructive_v1",
        "scale": scale.lower(),
        "utilization": float(utilization),
        "tightness": float(tightness),
        "seed": seed,
        "decimals": decimals,
        "alignment_minutes": settings.alignment_minutes,
        "utilization_tolerance": settings.utilization_tolerance,
        "max_attempts": settings.max_attempts,
        "event_search_limit": event_search_limit,
    }


def fingerprint_key(values: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(values, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def plan_identity(values: dict[str, Any], attempt: int) -> str:
    inputs = {"fingerprint": values, "attempt": attempt, "identity_version": 2, "stream_version": 1}
    return "constructive_v1.plan_v2." + fingerprint_key(inputs)
