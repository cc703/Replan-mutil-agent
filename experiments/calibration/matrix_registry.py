"""Fixed coordinate registry for controlled-overlay continuation."""

from itertools import product
from typing import Any

SCALES = ("S", "M", "L")
LOADS = (60, 80, 95)
TIGHTNESSES = (25, 50, 75)
LEVELS = ("light", "medium", "heavy")


def cell_id(scale: str, seed: int, load: int, tightness: int) -> str:
    """Return the registered unique, filename-safe cell identifier."""
    if scale not in SCALES or type(seed) is not int or seed not in range(30):
        raise ValueError("unregistered scale or seed")
    if (
        type(load) is not int
        or type(tightness) is not int
        or load not in LOADS
        or tightness not in TIGHTNESSES
    ):
        raise ValueError("unregistered load or tightness")
    return f"{scale.lower()}-{seed}-u{load}-t{tightness}"


def batch_for(seed: int, load: int, tightness: int) -> str:
    """Identify historical coverage or the preregistered continuation batch."""
    if seed < 3:
        return "C0" if load == 95 and tightness in (50, 75) else "RECONSTRUCTED"
    if seed == 3:
        return "C1"
    if seed < 6:
        return "C2"
    return "C3"


def registry() -> list[dict[str, Any]]:
    """Return all 810 cells with all 2430 severity placeholders."""
    rows = []
    for scale, seed, load, tightness in product(SCALES, range(30), LOADS, TIGHTNESSES):
        rows.append(
            {
                "case_id": cell_id(scale, seed, load, tightness),
                "scale": scale,
                "seed": seed,
                "load": load,
                "tightness": tightness,
                "batch": batch_for(seed, load, tightness),
                "status": "PENDING",
                "events": {level: "PENDING" for level in LEVELS},
            }
        )
    return rows


def select(
    batch: str, scale: str | None = None, first_seed: int | None = None
) -> list[dict[str, Any]]:
    """Select a fixed batch; C3 requires one scale and a three-seed shard."""
    if batch not in ("C0", "C1", "C2", "C3"):
        raise ValueError("invalid batch")
    if batch == "C3":
        if scale not in SCALES or type(first_seed) is not int or first_seed not in range(6, 30, 3):
            raise ValueError("C3 needs a registered scale and three-seed shard")
        return [
            r
            for r in registry()
            if r["batch"] == batch
            and r["scale"] == scale
            and first_seed <= r["seed"] < first_seed + 3
        ]
    if scale is not None or first_seed is not None:
        raise ValueError("only C3 uses shard selectors")
    return [r for r in registry() if r["batch"] == batch]
