"""Frozen preregistered scope for the S2 deadline diagnostic."""

from itertools import product
from typing import Any, cast

import yaml


def preregistered() -> tuple[tuple[int, int, str, int], ...]:
    """Return the ordered load, tightness, scale and seed cross product."""
    return tuple(product((60, 80), (50, 75), ("S", "M", "L"), (0, 1, 2)))


def cell_id(load: int, tightness: int, scale: str, seed: int) -> str:
    """Identify a cell without collisions between deadline tightness levels."""
    if (load, tightness, scale, seed) not in preregistered():
        raise ValueError("unregistered S2 cell")
    return f"{scale.lower()}-{seed}-u{load}-t{tightness}"


def parse_config(raw: bytes) -> dict[str, Any]:
    """Reject configurations that differ from the preregistered diagnostic."""
    expected = {
        "loads": [60, 80],
        "tightness": [50, 75],
        "scales": ["S", "M", "L"],
        "seeds": [0, 1, 2],
        "slack_span": 3,
        "tolerance_points": 1,
        "initial_seconds": 10,
        "workers": 8,
        "candidate_limit": 50000,
        "max_wall_minutes": 180,
    }
    config = yaml.safe_load(raw)
    if config != expected:
        raise ValueError("S2 configuration differs from preregistration")
    return cast(dict[str, Any], config)
