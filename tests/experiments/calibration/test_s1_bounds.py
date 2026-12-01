from fractions import Fraction
from experiments.calibration.s1_bounds import capacity_interval


def test_closed_capacity_interval_matches_fraction_oracle() -> None:
    for work in range(1, 150):
        for target in (80, 95):
            lo, hi = capacity_interval(work, target, 1)
            expected = [
                c
                for c in range(1, 200)
                if Fraction(target - 1, 100) <= Fraction(work, c) <= Fraction(target + 1, 100)
            ]
            assert list(range(lo, hi + 1)) == expected


def test_window_loss_bound_exhaustive_micro() -> None:
    # Disjoint processing intervals, arbitrary integer outage windows and open slots.
    from itertools import combinations

    for durations in ((3, 3, 3), (3, 4, 5), (4, 4, 4)):
        for starts in combinations(range(9), 3):
            intervals = [(s, s + d) for s, d in zip(starts, durations, strict=True)]
            if any(intervals[i][1] > intervals[i + 1][0] for i in range(2)):
                continue
            occupied = {x for a, b in intervals for x in range(a, b)}
            for left in range(12):
                for right in range(left + 1, 13):
                    hit = [
                        d
                        for (a, b), d in zip(intervals, durations, strict=True)
                        if a < right and left < b
                    ]
                    if not hit:
                        continue
                    loss = len(occupied.intersection(range(left, right)))
                    lower = 1 if len(hit) == 1 else 2 + sum(sorted(durations)[: len(hit) - 2])
                    assert loss >= lower


def test_construct_and_initial_certificate_are_pure() -> None:
    from pathlib import Path
    from experiments.calibration.s0_config import load_config as load_s0
    from experiments.calibration.s0_construct import build_s0_case
    from experiments.calibration.s1_config import load_config
    from experiments.calibration.s1_cells import build_cell
    from experiments.calibration.occupancy import open_device_capacity
    from scheduler_core.validate import validate
    from simulator.log import content_hash

    donor = build_s0_case("S", 0, "R3", load_s0(Path("experiments/configs/calibration/s0_v1.yaml")))
    config = load_config(Path("experiments/configs/calibration/s1_v1.yaml"))
    assert donor.instance is not None
    original = content_hash(donor)
    cell = build_cell(donor, 80, config)
    assert content_hash(donor) == original
    assert cell.status == "CONSTRUCTED"
    assert cell.instance is not None and cell.reference is not None and cell.alternate is not None
    assert sum(open_device_capacity(cell.instance).values()) == cell.selected_capacity
    assert (
        validate(cell.instance, cell.reference).passed
        and validate(cell.instance, cell.alternate).passed
    )
    assert cell.instance.tasks == donor.instance.tasks
    proof = build_cell(donor, 95, config)
    assert proof.status == "INIT_PROVEN_INFEASIBLE"
    assert proof.bounds["occupancy"] > proof.bounds["c_hi"]
    assert (
        proof.bounds["class_bounds"]["heavy"]["min_hits"] == 3 * len(donor.instance.tasks) // 10 + 1
    )
