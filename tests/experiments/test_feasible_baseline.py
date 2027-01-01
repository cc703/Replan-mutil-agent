"""Construction invariants on real-scale witnesses."""

import pytest
from scheduler_core.validate import validate
from simulator.log import content_hash

from experiments.feasible import construct_baseline
from experiments.feasible_contracts import BaselineSettings


@pytest.mark.parametrize("scale", ["S", "M", "L"])
@pytest.mark.parametrize("utilization", [0.6, 0.95])
def test_witness_reproducible_and_valid(scale: str, utilization: float) -> None:
    settings = BaselineSettings(strategy="constructive_v1")
    a = construct_baseline(scale, utilization, 0.75, 0, settings=settings, decimals=3)
    b = construct_baseline(scale, utilization, 0.75, 0, settings=settings, decimals=3)
    assert a.instance and a.base and b.instance and b.base
    assert validate(a.instance, a.base).passed
    assert content_hash(a.instance) == content_hash(b.instance)
    assert content_hash(a.base) == content_hash(b.base)
    actual = a.metadata["actual_utilization"]
    assert isinstance(actual, float)
    assert abs(actual - utilization) <= 0.01
    assert (
        a.instance.persons and a.instance.setups and a.instance.blocked and a.instance.precedences
    )
    assert all(x.start % 2 == 0 and x.end % 2 == 0 for x in a.base.assignments.values())


def test_changed_seed_changes_instance() -> None:
    settings = BaselineSettings(strategy="constructive_v1")
    a = construct_baseline("S", 0.8, 0.5, 0, settings=settings, decimals=3)
    b = construct_baseline("S", 0.8, 0.5, 1, settings=settings, decimals=3)
    assert content_hash(a.instance) != content_hash(b.instance)


def test_independent_validator_rejects_broken_constraints() -> None:
    from scheduler_core.models import BlockedWindow, PersonBlockedWindow, Precedence

    result = construct_baseline("S", 0.8, 0.5, 0, settings=BaselineSettings(), decimals=3)
    assert result.instance and result.base
    inst, base = result.instance, result.base
    assignment = next(iter(base.assignments.values()))
    task = next(t for t in inst.tasks if t.id == assignment.task_id)
    person = next(p for p in inst.persons if p.id == assignment.person_id)
    broken_person = person.model_copy(
        update={"blocked": [PersonBlockedWindow(start=assignment.start, end=assignment.end)]}
    )
    cases = [
        inst.model_copy(
            update={
                "blocked": inst.blocked
                + [
                    BlockedWindow(
                        device_id=assignment.device_id,
                        start=assignment.start,
                        end=assignment.end,
                        kind="CLOSED",
                    )
                ]
            }
        ),
        inst.model_copy(
            update={"persons": [broken_person if p.id == person.id else p for p in inst.persons]}
        ),
        inst.model_copy(
            update={
                "tasks": [
                    t.model_copy(update={"deadline": assignment.start, "deadline_level": "HARD"})
                    if t.id == task.id
                    else t
                    for t in inst.tasks
                ]
            }
        ),
    ]
    predecessor = next(t for t in inst.tasks if t.id != task.id)
    cases.append(
        inst.model_copy(
            update={
                "precedences": inst.precedences
                + [Precedence(pred=predecessor.id, succ=task.id, lag_min=inst.axis.horizon_slots)]
            }
        )
    )
    for broken in cases:
        assert not validate(broken, base).passed


def test_attempt_exhaustion_preserves_all_rejections() -> None:
    result = construct_baseline(
        "S", 1.0, 0.5, 0, settings=BaselineSettings(max_attempts=3), decimals=3
    )
    assert result.failure == "attempts_exhausted"
    assert result.instance is None and result.base is None
    assert [r["attempt"] for r in result.rejections] == [0, 1, 2]


def test_utilization_from_calendar_and_inputs_are_unchanged() -> None:
    settings = BaselineSettings()
    before = settings.model_dump_json()
    result = construct_baseline("M", 0.95, 0.5, 5, settings=settings, decimals=3)
    assert result.instance and result.base
    instance = result.instance
    total = 0
    for device in instance.devices:
        windows = sorted((w.start, w.end) for w in instance.blocked if w.device_id == device.id)
        merged: list[tuple[int, int]] = []
        for start, end in windows:
            if merged and start <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], end))
            else:
                merged.append((start, end))
        total += (
            instance.axis.horizon_slots - sum(end - start for start, end in merged)
        ) * device.capacity
    work = sum(t.duration * t.demand for t in instance.tasks)
    assert total == result.metadata["available"]
    assert work == result.metadata["work"]
    assert abs(work / total - 0.95) <= settings.utilization_tolerance
    assert settings.model_dump_json() == before


def test_setup_time_is_enforced() -> None:
    result = construct_baseline("S", 0.8, 0.5, 0, settings=BaselineSettings(), decimals=3)
    assert result.instance and result.base
    assignments = result.base.assignments
    ordered = sorted(assignments.values(), key=lambda a: (a.device_id, a.start))
    first, second = next((x, y) for x, y in zip(ordered, ordered[1:]) if x.device_id == y.device_id)
    shifted = second.model_copy(
        update={"start": first.end, "end": first.end + (second.end - second.start)}
    )
    broken = result.base.model_copy(
        update={"assignments": {**assignments, second.task_id: shifted}}
    )
    report = validate(result.instance, broken)
    assert any(v.code == "V2" for v in report.violations)


def test_identity_binds_all_generation_inputs_and_preserves_physics() -> None:
    from experiments.feasible_contracts import fingerprint, plan_identity

    settings = BaselineSettings()
    fp = fingerprint("S", 0.6, 0.25, 0, settings, 3, 100)
    original = plan_identity(fp, 0)
    for field, value in {
        "version": "other",
        "scale": "m",
        "utilization": 0.8,
        "tightness": 0.5,
        "seed": 1,
        "decimals": 4,
        "alignment_minutes": 5,
        "utilization_tolerance": 0.02,
        "max_attempts": 21,
        "event_search_limit": 101,
    }.items():
        assert plan_identity({**fp, field: value}, 0) != original
    assert plan_identity(fp, 1) != original
    a = construct_baseline("S", 0.6, 0.25, 0, settings=settings, decimals=3)
    b = construct_baseline("s", 0.6, 0.25, 0, settings=settings, decimals=3, event_search_limit=101)
    assert a.instance == b.instance and a.base and b.base
    assert a.base.assignments == b.base.assignments and a.base.id != b.base.id
    c = construct_baseline(
        "S", 0.6, 0.25, 0, settings=BaselineSettings(alignment_minutes=5), decimals=3
    )
    d = construct_baseline("S", 0.6, 0.25, 0, settings=settings, decimals=4)
    assert c.base and d.base and len({a.base.id, c.base.id, d.base.id}) == 3
    assert a.instance != c.instance


def test_group_depth_and_lags_against_dag() -> None:
    result = construct_baseline("S", 0.6, 0.25, 0, settings=BaselineSettings(), decimals=3)
    assert result.instance and result.base
    inst = result.instance
    depths = {t.id: 0 for t in inst.tasks}
    assignments = result.base.assignments
    for edge in sorted(inst.precedences, key=lambda e: assignments[e.succ].start):
        depths[edge.succ] = max(depths[edge.succ], depths[edge.pred] + 1)
    expected = [
        max(depths[t.id] for t in inst.tasks if t.experiment_id == f"g{i}") for i in range(6)
    ]
    assert result.metadata["group_depths"] == expected
    assert result.metadata["edge_lags"] == [
        {"pred": e.pred, "succ": e.succ, "lag_min": e.lag_min, "lag_max": e.lag_max}
        for e in inst.precedences
    ]


def test_identity_across_processes() -> None:
    import subprocess
    import sys

    script = "from experiments.feasible import construct_baseline; from experiments.feasible_contracts import BaselineSettings; print(construct_baseline('S',.6,.25,0,settings=BaselineSettings(),decimals=3).base.id)"
    outputs = [
        subprocess.check_output([sys.executable, "-c", script], text=True).strip() for _ in range(2)
    ]
    assert outputs[0] == outputs[1] and outputs[0].startswith("constructive_v1.plan_v2.")


def test_custom_five_minute_alignment_fails_unrepresentable_mapping() -> None:
    from experiments.slots import convert_baseline_plan

    result = construct_baseline(
        "S", 0.6, 0.25, 0, settings=BaselineSettings(alignment_minutes=5), decimals=3
    )
    assert result.base
    with pytest.raises(ValueError, match="not representable"):
        convert_baseline_plan(result.base, 5, 10)
