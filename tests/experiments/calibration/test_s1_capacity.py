from experiments.calibration.s1_capacity import capacities


def test_filter_before_limit_and_priority() -> None:
    assert capacities(80, 80, 90, 110, 100, 6, 4) == [104, 105, 100, 101, 102, 103]


def test_each_capacity_once_and_empty() -> None:
    values = capacities(95, 95, 94, 106, 98, 6, 3)
    assert len(values) == len(set(values))
    assert capacities(95, 95, 94, 96, 97, 6, 1) == []
