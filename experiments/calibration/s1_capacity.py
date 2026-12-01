"""Deterministic admissible capacity order."""

from fractions import Fraction


def capacities(
    work: int, target: int, lo: int, hi: int, occupancy: int, limit: int, reserve: int
) -> list[int]:
    """Filter proved insufficient values before retaining and prioritizing candidates."""
    nominal = Fraction(work * 100, target)
    nearest = sorted(range(max(lo, occupancy), hi + 1), key=lambda c: (abs(c - nominal), -c))[
        :limit
    ]
    return [c for c in nearest if c - occupancy >= reserve] + [
        c for c in nearest if c - occupancy < reserve
    ]
