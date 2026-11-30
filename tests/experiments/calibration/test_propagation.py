from scheduler_core.models import Precedence, Task
from experiments.calibration.propagation import earliest_completion
from tests.experiments.calibration.test_occupancy import sample


def test_earliest_with_windows_and_setup() -> None:
    inst = sample()
    assert earliest_completion(inst).earliest_completion == {"t": 10}
    inst.tasks[0].deadline = 9
    inst.tasks[0].deadline_level = "HARD"
    assert earliest_completion(inst).reason == "deadline"


def test_cycle_is_unknown() -> None:
    inst = sample()
    inst.tasks.append(
        Task(id="u", experiment_id="e", type="x", duration=1, compatible_devices=["d"])
    )
    inst.precedences = [Precedence(pred="t", succ="u"), Precedence(pred="u", succ="t")]
    result = earliest_completion(inst)
    assert result.impossible_task is None and result.reason == "cycle: unknown"


def test_earliest_against_slot_enumeration() -> None:
    inst = sample()
    for release in range(10):
        inst.tasks[0].release = release
        candidates = [
            s + 2
            for s in range(release, 9)
            if s >= 2 and all(not (s - 2 < w.end and w.start < s + 2) for w in inst.blocked)
        ]
        result = earliest_completion(inst)
        if candidates:
            assert result.earliest_completion["t"] == min(candidates)
        else:
            assert result.impossible_task == "t"


def test_negotiable_deadline_is_enforced_without_authorization() -> None:
    inst = sample()
    inst.tasks[0].deadline = 9
    assert inst.tasks[0].deadline_level == "NEGOTIABLE"
    assert earliest_completion(inst).reason == "deadline"
