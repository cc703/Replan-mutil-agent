"""Tests of fixed three-repeat method execution and failure accounting."""

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest
from experiments.calibration import matrix_methods
from experiments.contracts import Case, MethodResult
from experiments.repeats import expand_repeats, frozen_hash
from scheduler_core.axis import TimeAxis
from scheduler_core.io.artifacts import ArtifactStore
from scheduler_core.io.manifest import GitInfo
from scheduler_core.models import Device, Instance, ReplanParams, Task

CONFIG = Path("experiments/configs/calibration/matrix_methods_seed3.yaml")


def test_config_and_repeat_identity() -> None:
    config = matrix_methods.parse_config(CONFIG.read_bytes())
    instance = Instance(
        axis=TimeAxis(t0=datetime.now(timezone.utc), horizon_slots=8),
        devices=[Device(id="d", type="t")],
        tasks=[Task(id="a", experiment_id="e", type="t", duration=1, compatible_devices=["d"])],
    )
    case = Case(
        case_id="s-3-u60-t25",
        experiment="e1",
        scale="s",
        seed=3,
        repeat=0,
        factor="method",
        factor_value="default",
        severity="none",
        slot_minutes=5,
        instance=instance,
        base=None,
        events=[],
        context=None,
        params=ReplanParams(seed=3, total_budget_s=10, num_workers=8),
    )
    repeats = list(expand_repeats(case, config["repeats"]))
    assert [c.params.seed for c in repeats] == [3, 4, 5]
    assert len({frozen_hash(c) for c in repeats}) == 1
    with pytest.raises(ValueError):
        matrix_methods.parse_config(CONFIG.read_bytes().replace(b"repeats: 3", b"repeats: 1"))


def test_attempts_do_not_reuse_initial_and_retain_failures(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "scheduler_core.io.artifacts.git_info", lambda _: GitInfo(commit="a" * 40, dirty=True)
    )
    store = ArtifactStore(tmp_path / "artifacts")
    source = store.new_run("experiment", "matrix-method-inputs", "test", config=b"x")
    source.write_json("inputs/index.json", {"cells": []})
    source.finish("completed", outputs=["inputs/index.json"])
    instance = Instance(
        axis=TimeAxis(t0=datetime.now(timezone.utc), horizon_slots=8),
        devices=[Device(id="d", type="t")],
        tasks=[Task(id="a", experiment_id="e", type="t", duration=1, compatible_devices=["d"])],
    )
    case = Case(
        case_id="s-3-u60-t25",
        experiment="e1",
        scale="s",
        seed=3,
        repeat=0,
        factor="method",
        factor_value="default",
        severity="none",
        slot_minutes=5,
        instance=instance,
        base=None,
        events=[],
        context=None,
        params=ReplanParams(seed=3, total_budget_s=10, num_workers=8),
    )
    jobs = [
        (case.case_id, c, method) for c in expand_repeats(case, 3) for method in ("cp_sat", "edd")
    ]
    monkeypatch.setattr(matrix_methods, "jobs_for", lambda *_: ({"cells": []}, jobs))
    calls = []

    def execute(c: Case, method: str, _config: object) -> MethodResult:
        calls.append((c.repeat, c.params.seed, method))
        if method == "edd":
            raise RuntimeError("test failure")
        return MethodResult(status="no_plan", plan=None)

    monkeypatch.setattr(matrix_methods, "execute_method", execute)
    output = matrix_methods.run_methods(store, source.dir, CONFIG)
    result = json.loads((output / "methods/index.json").read_text(encoding="utf-8"))
    assert len(calls) == 6 and len(result["rows"]) == 6 and not result["pending"]
    assert [c for c in calls if c[2] == "cp_sat"] == [
        (0, 3, "cp_sat"),
        (1, 4, "cp_sat"),
        (2, 5, "cp_sat"),
    ]
    assert sum(x["status"] == "error" for x in result["rows"]) == 3
    assert all(x["cost"]["wall_seconds"] >= 0 for x in result["rows"])


def test_timeout_preserves_every_pending_attempt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "scheduler_core.io.artifacts.git_info", lambda _: GitInfo(commit="a" * 40, dirty=True)
    )
    store = ArtifactStore(tmp_path / "artifacts")
    source = store.new_run("experiment", "matrix-method-inputs", "test", config=b"x")
    source.write_json("inputs/index.json", {"cells": []})
    source.finish("completed", outputs=["inputs/index.json"])
    instance = Instance(
        axis=TimeAxis(t0=datetime.now(timezone.utc), horizon_slots=8),
        devices=[Device(id="d", type="t")],
        tasks=[Task(id="a", experiment_id="e", type="t", duration=1, compatible_devices=["d"])],
    )
    case = Case(
        case_id="s-3-u60-t25",
        experiment="e1",
        scale="s",
        seed=3,
        repeat=0,
        factor="method",
        factor_value="default",
        severity="none",
        slot_minutes=5,
        instance=instance,
        base=None,
        events=[],
        context=None,
        params=ReplanParams(seed=3, total_budget_s=10, num_workers=8),
    )
    jobs = [(case.case_id, c, m) for c in expand_repeats(case, 3) for m in ("cp_sat", "edd")]
    monkeypatch.setattr(matrix_methods, "jobs_for", lambda *_: ({"cells": []}, jobs))
    times = iter([0.0] + [10800.0] * 6)
    monkeypatch.setattr(time, "monotonic", lambda: next(times))
    output = matrix_methods.run_methods(store, source.dir, CONFIG)
    result = json.loads((output / "methods/index.json").read_text(encoding="utf-8"))
    assert not result["rows"] and len(result["pending"]) == 6
    assert json.loads((output / "manifest.json").read_text(encoding="utf-8"))["status"] == "partial"


def test_small_real_initial_solver_runs_three_times(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "scheduler_core.io.artifacts.git_info", lambda _: GitInfo(commit="a" * 40, dirty=True)
    )
    store = ArtifactStore(tmp_path / "artifacts")
    source = store.new_run("experiment", "matrix-method-inputs", "test", config=b"x")
    source.write_json("inputs/index.json", {"cells": []})
    source.finish("completed", outputs=["inputs/index.json"])
    instance = Instance(
        axis=TimeAxis(t0=datetime.now(timezone.utc), horizon_slots=8),
        devices=[Device(id="d", type="t")],
        tasks=[Task(id="a", experiment_id="e", type="t", duration=1, compatible_devices=["d"])],
    )
    case = Case(
        case_id="s-3-u60-t25",
        experiment="e1",
        scale="s",
        seed=3,
        repeat=0,
        factor="method",
        factor_value="default",
        severity="none",
        slot_minutes=5,
        instance=instance,
        base=None,
        events=[],
        context=None,
        params=ReplanParams(seed=3, total_budget_s=10, num_workers=8),
    )
    jobs = [(case.case_id, c, "cp_sat") for c in expand_repeats(case, 3)]
    monkeypatch.setattr(matrix_methods, "jobs_for", lambda *_: ({"cells": []}, jobs))
    output = matrix_methods.run_methods(store, source.dir, CONFIG)
    result = json.loads((output / "methods/index.json").read_text(encoding="utf-8"))
    assert len(result["rows"]) == 3 and not result["pending"]
    assert [row["repeat"] for row in result["rows"]] == [0, 1, 2]
    assert [row["cost"]["solver_calls"] for row in result["rows"]] == [1, 1, 1]


def test_registered_shards_cover_each_coordinate_once() -> None:
    import yaml
    from collections import Counter

    counts: Counter[tuple[str, int]] = Counter()
    paths = list(Path("experiments/configs/calibration").glob("matrix_methods_*.yaml"))
    assert len(paths) == 31
    for path in paths:
        config = matrix_methods.parse_config(path.read_bytes())
        counts.update((scale, seed) for scale in config["scales"] for seed in config["seeds"])
    assert counts == Counter({(scale, seed): 1 for scale in ("S", "M", "L") for seed in range(30)})
    bad = yaml.safe_load(CONFIG.read_bytes())
    bad.update(scales=["S"], seeds=[3, 4, 5])
    with pytest.raises(ValueError):
        matrix_methods.parse_config(yaml.safe_dump(bad).encode())


def test_resume_runs_only_pending(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "scheduler_core.io.artifacts.git_info", lambda _: GitInfo(commit="a" * 40, dirty=True)
    )
    store = ArtifactStore(tmp_path / "artifacts")
    source = store.new_run("experiment", "matrix-method-inputs", "test", config=b"x")
    source.write_json("inputs/index.json", {"cells": []})
    source.finish("completed", outputs=["inputs/index.json"])
    instance = Instance(
        axis=TimeAxis(t0=datetime.now(timezone.utc), horizon_slots=8),
        devices=[Device(id="d", type="t")],
        tasks=[Task(id="a", experiment_id="e", type="t", duration=1, compatible_devices=["d"])],
    )
    case = Case(
        case_id="s-3-u60-t25",
        experiment="e1",
        scale="s",
        seed=3,
        repeat=0,
        factor="method",
        factor_value="default",
        severity="none",
        slot_minutes=5,
        instance=instance,
        base=None,
        events=[],
        context=None,
        params=ReplanParams(seed=3, total_budget_s=10, num_workers=8),
    )
    jobs = [
        (case.case_id, c, method) for c in expand_repeats(case, 3) for method in ("cp_sat", "edd")
    ]
    monkeypatch.setattr(matrix_methods, "jobs_for", lambda *_: ({"cells": []}, jobs))
    called = []

    def execute(c: Case, method: str, _config: object) -> MethodResult:
        called.append((c.repeat, method))
        return MethodResult(status="no_plan", plan=None)

    monkeypatch.setattr(matrix_methods, "execute_method", execute)
    clock = time.monotonic
    times = iter([0.0, 0.0] + [10800.0] * 5)
    monkeypatch.setattr(time, "monotonic", lambda: next(times))
    prior = matrix_methods.run_methods(store, source.dir, CONFIG)
    monkeypatch.setattr(time, "monotonic", clock)
    resumed = matrix_methods.run_methods(store, source.dir, CONFIG, prior)
    index = json.loads((resumed / "methods/index.json").read_text(encoding="utf-8"))
    assert len(index["rows"]) == 6 and not index["pending"]
    assert len(called) == 6 and called.count((0, "cp_sat")) == 1
    previous = json.loads((prior / "methods/index.json").read_text(encoding="utf-8"))
    assert index["rows"][0] == previous["rows"][0]
    assert (resumed / index["rows"][0]["path"]).read_bytes() == (
        prior / previous["rows"][0]["path"]
    ).read_bytes()


@pytest.mark.parametrize("defect", ["initial", "event"])
def test_jobs_rejects_pending_outside_selected_shard(
    tmp_path: Path, defect: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from types import SimpleNamespace
    from typing import cast
    from experiments.calibration.matrix_registry import LEVELS, registry
    from experiments.calibration.matrix_inputs import sha
    from scheduler_core.io.artifacts import Run

    cells = []
    for coord in registry():
        cell = {
            **coord,
            "initial_status": "UNKNOWN",
            "initial": None,
            "events": {level: {"status": "NO_WITNESS", "input": None} for level in LEVELS},
        }
        cells.append(cell)
    assert cells[-1]["seed"] != 3
    if defect == "initial":
        cells[-1]["initial_status"] = "PENDING"
    else:
        cells[-1]["events"]["heavy"]["status"] = "PENDING"
    index = json.dumps({"schema_version": 1, "sources": [], "cells": cells}).encode()
    (tmp_path / "inputs").mkdir()
    (tmp_path / "inputs/index.json").write_bytes(index)
    (tmp_path / "config.yaml").write_bytes(b"x")
    manifest = SimpleNamespace(
        name="matrix-method-inputs",
        status="completed",
        outputs=["inputs/index.json"],
        config_sha256=sha(b"x"),
        metadata={"input_index_sha256": sha(index)},
    )
    source = cast(Run, SimpleNamespace(dir=tmp_path, manifest=manifest))
    with pytest.raises(ValueError, match="fully covered"):
        matrix_methods.jobs_for(source, matrix_methods.parse_config(CONFIG.read_bytes()))
    monkeypatch.setattr(matrix_methods, "Run", lambda *_: source)
    store = cast(ArtifactStore, SimpleNamespace(root=tmp_path))
    for resume in (None, tmp_path / "prior"):
        with pytest.raises(ValueError, match="fully covered"):
            matrix_methods.run_methods(store, tmp_path, CONFIG, resume)


def test_frozen_hash_consistent_across_processes(tmp_path: Path) -> None:
    import os
    import subprocess
    import sys

    instance = Instance(
        axis=TimeAxis(t0=datetime(2026, 1, 1, tzinfo=timezone.utc), horizon_slots=8),
        devices=[Device(id="d", type="t")],
        tasks=[Task(id="a", experiment_id="e", type="t", duration=1, compatible_devices=["d"])],
    )
    case = Case(
        case_id="s-3-u60-t25",
        experiment="e1",
        scale="s",
        seed=3,
        repeat=0,
        factor="method",
        factor_value="default",
        severity="none",
        slot_minutes=5,
        instance=instance,
        base=None,
        events=[],
        context=None,
        params=ReplanParams(seed=3, total_budget_s=10, num_workers=8),
    )
    case_path = tmp_path / "case.json"
    case_path.write_text(case.model_dump_json(), encoding="utf-8")
    script = (
        "from pathlib import Path; from experiments.contracts import Case; "
        "from experiments.repeats import frozen_hash; import sys; "
        "print(frozen_hash(Case.model_validate_json(Path(sys.argv[1]).read_bytes())))"
    )
    hashes = []
    for seed in ("1", "42"):
        env = {**os.environ, "PYTHONHASHSEED": seed}
        hashes.append(
            subprocess.check_output(
                [sys.executable, "-c", script, str(case_path)], env=env, text=True
            ).strip()
        )
    assert hashes == [frozen_hash(case)] * 2


def test_cross_process_resume_set_order_and_strict_case_comparison(tmp_path: Path) -> None:
    import copy
    import os
    import subprocess
    import sys

    from scheduler_core.models import Person

    names = {f"skill-{n}" for n in range(20)}
    instance = Instance(
        axis=TimeAxis(t0=datetime(2026, 1, 1, tzinfo=timezone.utc), horizon_slots=8),
        devices=[Device(id="d", type="t", capabilities=names), Device(id="d2", type="t")],
        persons=[Person(id="p", skills=names), Person(id="p2")],
        tasks=[
            Task(
                id="a",
                experiment_id="e",
                type="t",
                duration=1,
                compatible_devices=["d", "d2"],
                required_skills=names,
            )
        ],
    )
    case = Case(
        case_id="s-3-u60-t25",
        experiment="e1",
        scale="s",
        seed=3,
        repeat=0,
        factor="method",
        factor_value="default",
        severity="none",
        slot_minutes=5,
        instance=instance,
        base=None,
        events=[],
        context=None,
        params=ReplanParams(seed=3, total_budget_s=10, num_workers=8),
    )
    expected = case.model_dump(mode="json")
    reordered = copy.deepcopy(expected)
    for group, field in (
        ("persons", "skills"),
        ("devices", "capabilities"),
        ("tasks", "required_skills"),
    ):
        reordered["instance"][group][0][field].reverse()
    assert matrix_methods._same_resume_case(reordered, expected)
    for group, field in (
        ("persons", "skills"),
        ("devices", "capabilities"),
        ("tasks", "required_skills"),
    ):
        for change in ("duplicate", "type", "value"):
            damaged = copy.deepcopy(reordered)
            members = damaged["instance"][group][0][field]
            if change == "duplicate":
                members.append(members[0])
            elif change == "type":
                members[0] = 1
            else:
                members[0] = "tampered"
            assert not matrix_methods._same_resume_case(damaged, expected)
    damaged = copy.deepcopy(reordered)
    damaged["instance"]["devices"].reverse()
    assert not matrix_methods._same_resume_case(damaged, expected)
    damaged = copy.deepcopy(reordered)
    damaged["instance"]["tasks"][0]["compatible_devices"].reverse()
    assert not matrix_methods._same_resume_case(damaged, expected)
    damaged = copy.deepcopy(reordered)
    damaged["repeat"] = False
    assert not matrix_methods._same_resume_case(damaged, expected)

    store = ArtifactStore(tmp_path / "artifacts")
    source = store.new_run("experiment", "matrix-method-inputs", "test", config=b"x")
    source.write_json("inputs/index.json", {"cells": []})
    source.finish("completed", outputs=["inputs/index.json"])
    case_path = tmp_path / "case.json"
    case_path.write_text(case.model_dump_json(), encoding="utf-8")
    script = """
import sys, time
from pathlib import Path
from experiments.calibration import matrix_methods as m
from experiments.contracts import Case, MethodResult
from experiments.repeats import expand_repeats
from scheduler_core.io.artifacts import ArtifactStore
from scheduler_core.io.manifest import GitInfo
import scheduler_core.io.artifacts as artifacts
artifacts.git_info = lambda _: GitInfo(commit="a" * 40, dirty=True)
case = Case.model_validate_json(Path(sys.argv[1]).read_bytes())
jobs = [(case.case_id, c, method) for c in expand_repeats(case, 3) for method in ("cp_sat", "edd")]
m.jobs_for = lambda *_: ({"cells": []}, jobs)
m.execute_method = lambda *_: MethodResult(status="no_plan", plan=None)
if sys.argv[4] == "first":
    times = iter([0.0, 0.0] + [10800.0] * 5)
    time.monotonic = lambda: next(times)
result = m.run_methods(ArtifactStore(Path(sys.argv[2])), Path(sys.argv[3]),
    Path("experiments/configs/calibration/matrix_methods_seed3.yaml"),
    None if sys.argv[4] == "first" else Path(sys.argv[4]))
print(result)
"""

    def run(seed: str, prior: str) -> Path:
        env = {**os.environ, "PYTHONHASHSEED": seed}
        output = subprocess.check_output(
            [sys.executable, "-c", script, str(case_path), str(store.root), str(source.dir), prior],
            env=env,
            text=True,
        )
        return Path(output.strip().splitlines()[-1])

    prior = run("1", "first")
    previous = json.loads((prior / "methods/index.json").read_text(encoding="utf-8"))
    saved = json.loads((prior / previous["rows"][0]["path"]).read_text(encoding="utf-8"))
    order_script = (
        "from pathlib import Path; import sys,json; from experiments.contracts import Case; "
        "print(json.dumps(Case.model_validate_json(Path(sys.argv[1]).read_bytes())"
        ".model_dump(mode='json')['instance']['persons'][0]['skills']))"
    )
    env = {**os.environ, "PYTHONHASHSEED": "42"}
    other_order = json.loads(
        subprocess.check_output(
            [sys.executable, "-c", order_script, str(case_path)], env=env, text=True
        )
    )
    assert saved["case"]["instance"]["persons"][0]["skills"] != other_order
    resumed = run("42", str(prior))
    result = json.loads((resumed / "methods/index.json").read_text(encoding="utf-8"))
    assert len(result["rows"]) == 6 and not result["pending"]
    assert (resumed / result["rows"][0]["path"]).read_bytes() == (
        prior / previous["rows"][0]["path"]
    ).read_bytes()
