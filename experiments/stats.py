"""Paired nonparametric statistics, with explicit sample sizes."""

from math import erf, sqrt
import numpy as np


def wilcoxon(differences: list[float]) -> dict[str, object]:
    """Two-sided signed-rank test; exact sign enumeration for up to 20 nonzero pairs."""
    d = np.asarray([x for x in differences if x != 0], dtype=float)
    n = len(d)
    if not n:
        return {"n": 0, "p": 1.0, "rank_biserial": 0.0, "method": "all_zero"}
    order = np.argsort(np.abs(d), kind="stable")
    ranks = np.empty(n)
    i = 0
    ties = []
    while i < n:
        j = i + 1
        while j < n and abs(d[order[j]]) == abs(d[order[i]]):
            j += 1
        ranks[order[i:j]] = (i + 1 + j) / 2
        ties.append(j - i)
        i = j
    positive = float(ranks[d > 0].sum())
    total = float(ranks.sum())
    effect = (2 * positive - total) / total
    if n <= 20:
        doubled = [int(2 * x) for x in ranks]
        counts = {0: 1}
        for rank in doubled:
            updated = counts.copy()
            for value, count in counts.items():
                updated[value + rank] = updated.get(value + rank, 0) + count
            counts = updated
        distance = abs(2 * positive - total)
        p = sum(
            count for value, count in counts.items() if abs(value - total) >= distance - 1e-12
        ) / (2**n)
        method = "exact_signs"
    else:
        variance = sum(float(x * x) for x in ranks) / 4
        z = max(0.0, abs(positive - total / 2) - 0.5) / sqrt(variance)
        p = 1 - erf(z / sqrt(2))
        method = "normal_tie_corrected"
    return {"n": n, "p": p, "rank_biserial": effect, "method": method}


def holm(values: list[float]) -> list[float]:
    """Holm-adjust a single explicitly selected comparison family."""
    result = [0.0] * len(values)
    maximum = 0.0
    for position, index in enumerate(sorted(range(len(values)), key=values.__getitem__)):
        maximum = max(maximum, min(1.0, (len(values) - position) * values[index]))
        result[index] = maximum
    return result


def bootstrap_ci(differences: list[float], samples: int, seed: int) -> tuple[float, float] | None:
    """Percentile CI of mean paired difference, resampling independent cases."""
    if len(differences) < 2 or samples < 1:
        return None
    values = np.asarray(differences, dtype=float)
    rng = np.random.default_rng(seed)
    means = np.mean(values[rng.integers(0, len(values), size=(samples, len(values)))], axis=1)
    low, high = np.quantile(means, [0.025, 0.975])
    return float(low), float(high)
