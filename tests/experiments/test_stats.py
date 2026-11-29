from typing import cast

from experiments.stats import bootstrap_ci, holm, wilcoxon


def test_exact_ties_and_zeros() -> None:
    result = wilcoxon([1, 1, -1, 0])
    assert result["p"] == 1.0
    assert abs(cast(float, result["rank_biserial"]) - 1 / 3) < 1e-12
    assert wilcoxon([0, 0])["method"] == "all_zero"
    assert wilcoxon([1])["p"] == 1.0


def test_holm_and_bootstrap() -> None:
    assert holm([0.01, 0.04, 0.03]) == [0.03, 0.06, 0.06]
    assert bootstrap_ci([1, 2, 3], 1000, 42) == bootstrap_ci([1, 2, 3], 1000, 42)
    assert bootstrap_ci([1], 100, 42) is None
