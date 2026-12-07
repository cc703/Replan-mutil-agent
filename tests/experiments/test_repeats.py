"""Frozen inputs are expanded independently of solver seeds."""

from pathlib import Path
import pytest
from scheduler_core.models import DeviceOutage, Instance, Plan, ReplanParams
from experiments.cases import build_cases
from experiments.config import load_config
from experiments.contracts import input_hash
from experiments.repeats import frozen_hash


def test_repeat_freezes_input_and_isolates_copies() -> None:
    config = load_config(Path("experiments/configs/experiments/smoke-e1-e2.yaml"))
    config = config.model_copy(update={"seeds": [22], "repeats": 3})
    cases = list(build_cases(config))
    for group in (cases[:3], cases[3:]):
        assert len(group) == 3
        assert [x.repeat for x in group] == [0, 1, 2]
        assert [x.params.seed for x in group] == [22, 23, 24]
        assert len({x.metadata["frozen_input_sha256"] for x in group}) == 1
        assert len({input_hash(x) for x in group}) == 3
        assert all(frozen_hash(x) == x.metadata["frozen_input_sha256"] for x in group)
        group[0].metadata["mutation"] = True
        assert "mutation" not in group[1].metadata


def test_base_is_constructed_once_even_when_repeated(monkeypatch: pytest.MonkeyPatch) -> None:
    import experiments.cases as cases_module

    config = load_config(Path("experiments/configs/experiments/smoke-e1-e2.yaml"))
    config = config.model_copy(update={"seeds": [22], "repeats": 3})
    original = cases_module._initial_plan
    calls: list[int] = []

    def counted(instance: Instance, params: ReplanParams) -> Plan | None:
        calls.append(params.seed)
        if len(calls) > 1:
            return None
        return original(instance, params)

    monkeypatch.setattr(cases_module, "_initial_plan", counted)
    result = list(build_cases(config))
    assert calls == [22]
    assert all(c.base is not None for c in result[3:])
    assert all(c.events == result[3].events for c in result[3:])


def test_failed_base_is_frozen(monkeypatch: pytest.MonkeyPatch) -> None:
    import experiments.cases as cases_module

    config = load_config(Path("experiments/configs/experiments/smoke-e1-e2.yaml"))
    config = config.model_copy(update={"seeds": [22], "repeats": 3, "experiments": ["e2"]})
    calls: list[int] = []

    def fail(instance: Instance, params: ReplanParams) -> None:
        calls.append(params.seed)
        return None

    monkeypatch.setattr(cases_module, "_initial_plan", fail)
    result = list(build_cases(config))
    assert calls == [22]
    assert [case.failure for case in result] == ["initial_plan_unavailable"] * 3
    assert len({c.metadata["frozen_input_sha256"] for c in result}) == 1


def test_e5_retimed_baseline_is_solved_once(monkeypatch: pytest.MonkeyPatch) -> None:
    import experiments.cases as cases_module

    config = load_config(Path("experiments/configs/experiments/smoke-e1-e5.yaml"))
    config = config.model_copy(update={"experiments": ["e5"], "seeds": [22], "repeats": 3})
    original = cases_module._initial_plan
    calls: list[int] = []

    def counted(instance: Instance, params: ReplanParams) -> Plan | None:
        calls.append(instance.axis.slot_minutes)
        return original(instance, params)

    monkeypatch.setattr(cases_module, "_initial_plan", counted)
    cases = list(build_cases(config))
    coarse = [c for c in cases if c.factor == "slot_minutes" and c.factor_value == "10"]
    assert calls.count(5) == 1 and calls.count(10) == 1
    assert len(coarse) == 3
    assert len({c.metadata["frozen_input_sha256"] for c in coarse}) == 1
    assert coarse[0].base == coarse[1].base == coarse[2].base


@pytest.mark.parametrize("name", ["deadline", "base", "event", "context", "clock"])
def test_frozen_hash_rejects_all_input_component_drift(name: str) -> None:
    import json
    import pytest
    from experiments.contracts import ResultRow
    from experiments.repeat_reporting import summarize

    config = load_config(Path("experiments/configs/experiments/smoke-e1-e2.yaml"))
    config = config.model_copy(update={"seeds": [22], "experiments": ["e2"]})
    original = next(build_cases(config))
    assert original.base is not None and original.context is not None
    assert original.context.snapshot is not None and original.events
    changes: dict[str, dict[str, object]] = {}
    tasks = list(original.instance.tasks)
    tasks[0] = tasks[0].model_copy(update={"deadline": (tasks[0].deadline or 0) + 1})
    changes["deadline"] = {"instance": original.instance.model_copy(update={"tasks": tasks})}
    changes["base"] = {
        "base": original.base.model_copy(update={"id": original.base.id + "-changed"})
    }
    assert isinstance(original.events[0], DeviceOutage)
    changes["event"] = {
        "events": [original.events[0].model_copy(update={"end": original.events[0].end + 1})]
    }
    snapshot = original.context.snapshot.model_copy(update={"plan_id": "changed"})
    changes["context"] = {"context": original.context.model_copy(update={"snapshot": snapshot})}
    changes["clock"] = {
        "instance": original.instance.model_copy(update={"now": original.instance.now + 1})
    }

    def result(repeat: int, digest: str) -> ResultRow:
        return ResultRow(
            case_id="c",
            experiment="e2",
            scale="s",
            seed=22,
            repeat=repeat,
            factor="method",
            factor_value="default",
            severity="light",
            slot_minutes=5,
            method="m",
            source="offline",
            status="ok",
            input_sha256="i",
            event_sha256="e",
            generated=True,
            valid=True,
            extra_json=json.dumps({"case_metadata": {"frozen_input_sha256": digest}}),
        )

    changed = original.model_copy(update=changes[name])
    assert frozen_hash(changed) != frozen_hash(original)
    with pytest.raises(ValueError, match="drift"):
        summarize([result(0, frozen_hash(original)), result(1, frozen_hash(changed))], 3)
    altered_metrics = original.base.metrics.model_copy(
        update={"solve_seconds": original.base.metrics.solve_seconds + 1}
    )
    altered_base = original.base.model_copy(update={"metrics": altered_metrics})
    assert frozen_hash(original.model_copy(update={"base": altered_base})) == frozen_hash(original)
