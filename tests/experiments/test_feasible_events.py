"""Event strength and sequence invariants."""

from typing import Any

import pytest
from scheduler_core.models import DeviceOutage
from experiments.events import direct_affected
from experiments.feasible import construct_baseline
from experiments.feasible_contracts import BaselineSettings
from experiments.feasible_events import build_event_bundle
from simulator.engine import Simulator
from simulator.scenarios import Scenario


@pytest.mark.parametrize("severity,count", [("light", 2), ("medium", 3), ("heavy", 5)])
def test_event_bundle(severity: str, count: int) -> None:
    result = construct_baseline("S", 0.95, 0.75, 0, settings=BaselineSettings(), decimals=3)
    assert result.instance and result.base
    bundle = build_event_bundle(result.instance, result.base, severity, search_limit=1000)
    assert bundle.anchor and len(bundle.sequence) == count and bundle.anchor in bundle.sequence
    hit, waiting = direct_affected(result.base, result.instance, bundle.anchor)
    assert {
        "light": 0 < 100 * hit < 10 * waiting,
        "medium": 10 * waiting <= 100 * hit <= 30 * waiting,
        "heavy": 100 * hit > 30 * waiting,
    }[severity]
    for i, x in enumerate(bundle.sequence):
        for y in bundle.sequence[i + 1 :]:
            assert x.device_id != y.device_id or x.end <= y.start or y.end <= x.start
    engine = Simulator(result.instance, result.base, Scenario(duration_sigma=0), lambda *_: None, 0)
    for event in bundle.sequence:
        engine.inject(event, event.start)
    assert engine.run(result.instance.axis.horizon_slots).counters["events"] > 0


def test_sequences_are_deterministic_and_all_faults_reach_simulator() -> None:
    from simulator.log import DeviceFault, content_hash, parse_log

    result = construct_baseline("S", 0.95, 0.75, 0, settings=BaselineSettings(), decimals=3)
    assert result.instance and result.base
    before = content_hash(result.instance), content_hash(result.base)
    for severity in ("light", "medium", "heavy"):
        bundle = build_event_bundle(result.instance, result.base, severity, search_limit=1000)
        repeated = build_event_bundle(result.instance, result.base, severity, search_limit=1000)
        assert bundle.model_dump() == repeated.model_dump()
        assert bundle.sequence == sorted(
            bundle.sequence, key=lambda e: (e.start, e.device_id, e.end)
        )
        engine = Simulator(
            result.instance, result.base, Scenario(duration_sigma=0), lambda *_: None, 0
        )
        for event in bundle.sequence:
            engine.inject(event, event.start)
        run = engine.run(result.instance.axis.horizon_slots)
        faults = [
            entry
            for entry in parse_log(run.log)
            if isinstance(entry, DeviceFault) and entry.source == "injected"
        ]
        assert len(faults) == len(bundle.sequence)
    assert (content_hash(result.instance), content_hash(result.base)) == before


def test_exact_severity_boundaries_and_setup_only_contact() -> None:
    from scheduler_core.models import DeviceOutage

    result = construct_baseline("S", 0.8, 0.5, 0, settings=BaselineSettings(), decimals=3)
    assert result.instance and result.base
    inst, base = result.instance, result.base
    key = result.metadata["key_device"]
    key_items = sorted(
        (a for a in base.assignments.values() if a.device_id == key), key=lambda a: a.start
    )
    assert len(key_items) == 7
    for count in (2, 6, 7):
        outage = DeviceOutage(
            device_id=key_items[0].device_id, start=key_items[0].start, end=key_items[count - 1].end
        )
        assert direct_affected(base, inst, outage) == (count, 20)
    setup_only = DeviceOutage(
        device_id=key_items[0].device_id, start=key_items[0].start - 2, end=key_items[0].start
    )
    assert direct_affected(base, inst, setup_only) == (0, 20)
    # With at most six assignments on any device, 30% cannot qualify as heavy.
    moved = key_items[-1].model_copy(
        update={"device_id": next(d.id for d in inst.devices if d.id != key)}
    )
    limited = base.model_copy(update={"assignments": {**base.assignments, moved.task_id: moved}})
    heavy = build_event_bundle(inst, limited, "heavy", search_limit=1000)
    assert heavy.anchor is None and heavy.failure == "no_single_event_in_severity_band"
    # One of ten waiting tasks is exactly 10%, and cannot be a light event.
    waiting_ids = set(list(base.assignments)[:10])
    half_waiting = inst.model_copy(
        update={
            "tasks": [
                t.model_copy(update={"status": "PENDING" if t.id in waiting_ids else "DONE"})
                for t in inst.tasks
            ]
        }
    )
    light = build_event_bundle(half_waiting, base, "light", search_limit=1000)
    assert light.anchor is None and light.failure == "no_single_event_in_severity_band"


def test_candidates_are_lazy_and_keep_original_order(monkeypatch: pytest.MonkeyPatch) -> None:
    import experiments.feasible_events as module

    result = construct_baseline("S", 0.95, 0.75, 0, settings=BaselineSettings(), decimals=3)
    assert result.instance and result.base
    base, inst = result.base, result.instance
    grouped = {
        d.id: sorted(
            (a for a in base.assignments.values() if a.device_id == d.id),
            key=lambda a: (a.start, a.task_id),
        )
        for d in inst.devices
    }
    expected = []
    for device in sorted(grouped, key=lambda x: (-len(grouped[x]), x)):
        items = grouped[device]
        widths = sorted(
            range(1, len(items) + 1), key=lambda x: abs(100 * x - 20 * len(base.assignments))
        )
        for width in widths:
            for i in range(len(items) - width + 1):
                expected.append((device, items[i].start, items[i + width - 1].end))
    created = []

    def counted(**kwargs: Any) -> DeviceOutage:
        created.append((kwargs["device_id"], kwargs["start"], kwargs["end"]))
        return DeviceOutage(**kwargs)

    monkeypatch.setattr(module, "DeviceOutage", counted)
    monkeypatch.setattr(module, "direct_affected", lambda *_: (0, 20))
    bundle = module.build_event_bundle(inst, base, "medium", search_limit=7)
    assert bundle.anchor is None and bundle.metadata["candidate_count"] == 7
    assert created == expected[:7] and len(expected) > len(created)
