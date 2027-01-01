from copy import deepcopy
from datetime import datetime, timezone
from typing import Literal

import pytest

from experiments.calibration import matrix_replay, s1_classify
from experiments.calibration.s1_bounds import calculate_bounds
from experiments.calibration.s1_records import S1Cell
from scheduler_core.axis import TimeAxis
from scheduler_core.models import Assignment, Device, Instance, Plan, Task
from scheduler_core.validation_context import DeadlineAuthorization


def sample(
    deadline: int | None = 7, level: Literal["HARD", "NEGOTIABLE"] = "NEGOTIABLE"
) -> tuple[S1Cell, Plan]:
    instance = Instance(
        axis=TimeAxis(t0=datetime(2020, 1, 1, tzinfo=timezone.utc), horizon_slots=20),
        devices=[Device(id="d", type="x")],
        tasks=[
            Task(
                id="t",
                experiment_id="e",
                type="x",
                duration=3,
                compatible_devices=["d"],
                deadline=deadline,
                deadline_level=level,
            )
        ],
    )
    base = Plan(
        id="base", assignments={"t": Assignment(task_id="t", device_id="d", start=3, end=6)}
    )
    witness = Plan(
        id="witness", assignments={"t": Assignment(task_id="t", device_id="d", start=8, end=11)}
    )
    bounds = calculate_bounds(instance, 80, 1)
    bounds["class_bounds"]["heavy"]["proved"] = False
    cell = S1Cell(
        case_id="s-0-u80",
        source_case_id="source",
        scale="S",
        seed=0,
        target=80,
        status="CONSTRUCTED",
        bounds=bounds,
        instance=instance,
        reference=witness,
        alternate=witness,
        regions=[{"device_id": "d", "start": 3, "end": 7}],
    )
    return cell, base


@pytest.mark.parametrize("level", ["HARD", "NEGOTIABLE"])
def test_fixed_v5_proof_and_prefixes(level: Literal["HARD", "NEGOTIABLE"]) -> None:
    cell, base = sample(level=level)
    before = deepcopy((cell, base))
    for limit in (0, 1, 3, 100):
        expected = s1_classify.replay_event(cell, base, "heavy", limit)
        actual, stats = matrix_replay.replay_event_with_stats(cell, base, "heavy", limit)
        assert actual == expected
    assert stats.proof_hits > 0
    assert stats.post_calls == stats.validate_calls + stats.proof_hits
    assert (cell, base) == before


@pytest.mark.parametrize("deadline", [None, 11])
def test_non_late_witness_still_validated(deadline: int | None) -> None:
    cell, base = sample(deadline)
    expected = s1_classify.replay_event(cell, base, "heavy", 100)
    actual, stats = matrix_replay.replay_event_with_stats(cell, base, "heavy", 100)
    assert actual == expected
    assert actual["status"] == "ACCEPTED"
    assert stats.proof_hits == 0


def test_authorized_post_falls_back(monkeypatch: pytest.MonkeyPatch) -> None:
    cell, base = sample()
    original = matrix_replay._post

    def authorized(case: object, event: object) -> object:
        post = original(case, event)  # type: ignore[arg-type]
        assert post.context is not None
        post.context.deadline_authorizations.append(
            DeadlineAuthorization(
                task_id="t",
                plan_id="witness",
                original_deadline=7,
                relaxed_deadline=11,
                confirmation_id="c",
                acted_at=0,
            )
        )
        return post

    monkeypatch.setattr(matrix_replay, "_post", authorized)
    monkeypatch.setattr(s1_classify, "_post", authorized)
    expected = s1_classify.replay_event(cell, base, "heavy", 100)
    actual, stats = matrix_replay.replay_event_with_stats(cell, base, "heavy", 100)
    assert actual == expected
    assert actual["status"] == "ACCEPTED"
    assert stats.proof_hits == 0


def test_post_errors_are_not_hidden(monkeypatch: pytest.MonkeyPatch) -> None:
    cell, base = sample()
    original = matrix_replay._post
    calls = 0

    def failing(case: object, event: object) -> object:
        nonlocal calls
        calls += 1
        if calls == 3:
            raise ValueError("duplicate FAULT")
        return original(case, event)  # type: ignore[arg-type]

    monkeypatch.setattr(matrix_replay, "_post", failing)
    with pytest.raises(ValueError, match="duplicate FAULT"):
        matrix_replay.replay_event(cell, base, "heavy", 100)


def test_changed_post_tasks_force_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    cell, base = sample()
    original = matrix_replay._post

    def changed(case: object, event: object) -> object:
        post = original(case, event)  # type: ignore[arg-type]
        task = post.instance.tasks[0].model_copy(update={"deadline": None})
        post.instance = post.instance.model_copy(update={"tasks": [task]})
        return post

    monkeypatch.setattr(matrix_replay, "_post", changed)
    monkeypatch.setattr(s1_classify, "_post", changed)
    expected = s1_classify.replay_event(cell, base, "heavy", 100)
    actual, stats = matrix_replay.replay_event_with_stats(cell, base, "heavy", 100)
    assert actual == expected
    assert stats.proof_hits == 0
    assert stats.validate_calls > 0


def test_other_failure_is_not_a_deadline_proof() -> None:
    cell, base = sample(None)
    assert cell.reference is not None and cell.alternate is not None
    for witness in (cell.reference, cell.alternate):
        witness.assignments["t"] = witness.assignments["t"].model_copy(update={"end": 12})
    expected = s1_classify.replay_event(cell, base, "heavy", 100)
    actual, stats = matrix_replay.replay_event_with_stats(cell, base, "heavy", 100)
    assert actual == expected
    assert stats.validate_calls > 1
    assert stats.proof_hits == 0
