"""Strict registration and immutable budgets for matrix shards."""

from pathlib import Path
from typing import Any
import yaml
from experiments.calibration.matrix_registry import select

EXPECTED = {
    "family": "controlled_overlay_v1",
    "solver_seconds": 10,
    "workers": 8,
    "offset_attempts": 16,
    "capacity_attempts": 6,
    "candidate_limit": 50000,
    "tolerance_points": 1,
    "max_wall_minutes": 180,
}


def parse_config(raw: bytes) -> dict[str, Any]:
    """Reject changed budgets, unknown fields, or nonregistered shard selectors."""
    data = yaml.safe_load(raw)
    if not isinstance(data, dict) or set(data) != set(EXPECTED) | {"batch", "scale", "first_seed"}:
        raise ValueError("invalid matrix configuration fields")
    if any(type(data[k]) is not type(v) or data[k] != v for k, v in EXPECTED.items()):
        raise ValueError("matrix preregistered constants differ")
    select(data["batch"], data["scale"], data["first_seed"])
    return data


def load_config(path: Path) -> dict[str, Any]:
    return parse_config(path.read_bytes())
