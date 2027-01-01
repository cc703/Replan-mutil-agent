from pathlib import Path
from datetime import datetime, timezone
from typing import Any
import time

from experiments.calibration.matrix_inputs import sha

import pytest
from experiments.calibration import matrix_method_audit as audit, matrix_methods
from experiments.contracts import Case, MethodResult
from experiments.repeats import expand_repeats
from scheduler_core.axis import TimeAxis
from scheduler_core.io.artifacts import ArtifactStore
from scheduler_core.io.manifest import GitInfo
from scheduler_core.models import Device, Instance, ReplanParams, Task

CONFIG = Path("experiments/configs/calibration/matrix_methods_seed3.yaml")


def test_shard_checks_expected_jobs_and_payload(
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
        metadata={"utilization": 0.6, "deadline_tightness": 0.25},
    )
    index = {
        "cells": [{"case_id": case.case_id, "scale": "S", "seed": 3, "initial_status": "certified"}]
    }
    jobs = [
        (case.case_id, repeated, method)
        for repeated in expand_repeats(case, 3)
        for method in ("cp_sat", "edd")
    ]
    monkeypatch.setattr(matrix_methods, "jobs_for", lambda *_: (index, jobs))
    monkeypatch.setattr(
        matrix_methods, "execute_method", lambda *_: MethodResult(status="no_plan", plan=None)
    )
    shard = matrix_methods.run_methods(store, source.dir, CONFIG)
    rows, pending = audit.audit_shard(store.root, shard, source.dir, index, {case.case_id: case})
    assert len(rows) == 6 and not pending
    wrong = case.model_copy(deep=True)
    wrong.instance.tasks[0].duration = 2
    with pytest.raises(ValueError, match="case, seed"):
        audit.audit_shard(store.root, shard, source.dir, index, {case.case_id: wrong})
    with pytest.raises(ValueError, match="missing, duplicate"):
        audit.audit_shard(store.root, shard, source.dir, index, {})
    with monkeypatch.context() as temporary:
        ticks = iter([0.0, 0.0] + [10800.0] * 5)
        temporary.setattr(time, "monotonic", lambda: next(ticks))
        partial = matrix_methods.run_methods(store, source.dir, CONFIG)
    before, waiting = audit.audit_shard(
        store.root, partial, source.dir, index, {case.case_id: case}
    )
    assert len(before) == 1 and len(waiting) == 5
    resumed = matrix_methods.run_methods(store, source.dir, CONFIG, partial)
    after, waiting = audit.audit_shard(store.root, resumed, source.dir, index, {case.case_id: case})
    assert len(after) == 6 and not waiting and before[0] in after
    import os
    import stat

    row_path = shard / rows[0]["path"]
    os.chmod(row_path, stat.S_IWRITE | stat.S_IREAD)
    row_path.write_bytes(row_path.read_bytes() + b" ")
    with pytest.raises(ValueError, match="row hash"):
        audit.audit_shard(store.root, shard, source.dir, index, {case.case_id: case})


def test_reject_duplicate_json_keys() -> None:
    with pytest.raises(ValueError, match="duplicate"):
        audit._json(b'{"x":1,"x":2}')


def test_overlapping_shards_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    identity = {"source_case_id": "a", "case_id": "a", "repeat": 0, "method": "edd"}
    from contextlib import contextmanager

    @contextmanager
    def view(*_: Any) -> Any:
        yield Path("."), Path("."), [Path("one"), Path("two")]

    monkeypatch.setattr(audit, "_method_view", view)
    monkeypatch.setattr(audit, "_audit_inputs", lambda *_: ({}, {}))
    monkeypatch.setattr(audit, "audit_shard", lambda *_: ([], [identity]))
    with pytest.raises(ValueError, match="overlapping"):
        audit.audit(Path("."), Path("."), [Path("one"), Path("two")])


def test_registry_and_source_hash_are_checked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import json
    import yaml
    from experiments.calibration.matrix_registry import LEVELS, registry

    monkeypatch.setattr(
        "scheduler_core.io.artifacts.git_info", lambda _: GitInfo(commit="a" * 40, dirty=True)
    )
    store = ArtifactStore(tmp_path / "artifacts")
    paths = []
    for i in range(4):
        path = store.root / f"source{i}"
        path.mkdir(parents=True)
        (path / "manifest.json").write_bytes(f"source{i}".encode())
        paths.append(path)
    config = yaml.safe_dump(
        dict(
            zip(
                ("root", "s0_cases", "s0_certified", "s1", "s2"),
                map(str, [store.root, *paths]),
                strict=True,
            )
        )
    ).encode()
    sources = [
        {
            "run": p.relative_to(store.root).as_posix(),
            "manifest_sha256": sha((p / "manifest.json").read_bytes()),
        }
        for p in paths
    ]
    cells = [
        {
            **coord,
            "initial_status": "INIT_NOT_CONSTRUCTED",
            "initial": None,
            "events": {
                level: {"status": "INIT_NOT_CONSTRUCTED", "input": None} for level in LEVELS
            },
        }
        for coord in registry()
    ]

    observations = [
        {
            "case_id": coord["case_id"],
            "initial_status": "INIT_NOT_CONSTRUCTED",
            "instance": None,
            "baseline": None,
            "initial_now": None,
            "events": {
                level: {"status": "INIT_NOT_CONSTRUCTED", "event": None, "now": None}
                for level in LEVELS
            },
        }
        for coord in registry()
    ]
    monkeypatch.setattr(audit, "audited_reconstructed", lambda _: observations)

    def freeze(entries: list[dict[str, Any]]) -> Path:
        index = {"schema_version": 1, "sources": sources, "cells": entries}
        encoded = (json.dumps(index, ensure_ascii=False, allow_nan=False, indent=2) + "\n").encode()
        run = store.new_run(
            "experiment",
            "matrix-method-inputs",
            "test",
            config=config,
            inputs=[x["run"] for x in sources],
            metadata={"source_config_sha256": sha(config), "input_index_sha256": sha(encoded)},
        )
        run.write_json("inputs/index.json", index)
        run.finish("completed", outputs=["inputs/index.json"])
        return run.dir

    good = freeze(cells)
    index, cases = audit.audit_inputs(store.root, good)
    assert len(index["cells"]) == 810 and not cases
    report = audit.audit(store.root, good, [])
    assert len(report["cells"]) == 810 and not report["rows"] and not report["pending"]
    for kind in ("initial", "event", "missing", "missing_event"):
        import copy

        broken = copy.deepcopy(observations)
        if kind == "missing":
            broken.pop()
        elif kind == "initial":
            broken[-1]["initial_status"] = "PENDING"
        elif kind == "missing_event":
            del broken[-1]["events"]["heavy"]
        else:
            broken[-1]["events"]["heavy"]["status"] = "PENDING"
        monkeypatch.setattr(audit, "audited_reconstructed", lambda _, rows=broken: rows)
        with pytest.raises(ValueError, match="registry|pending"):
            audit.audit_inputs(store.root, good)
    monkeypatch.setattr(audit, "audited_reconstructed", lambda _: observations)
    short = freeze(cells[:-1])
    with pytest.raises(ValueError, match="registry"):
        audit.audit_inputs(store.root, short)
    sources.append(sources[-1].copy())
    duplicate_source = freeze(cells)
    with pytest.raises(ValueError, match="duplicate source binding"):
        audit.audit_inputs(store.root, duplicate_source)
    sources.pop()
    coordinate = registry()[0]
    events = {level: {"status": "INIT_UNRESOLVED", "event": None, "now": None} for level in LEVELS}
    monkeypatch.setattr(
        audit,
        "audited_reconstructed",
        lambda _: [
            {
                "case_id": coordinate["case_id"],
                "initial_status": "certified",
                "instance": None,
                "baseline": None,
                "initial_now": None,
                "events": events,
            },
            *observations[1:],
        ],
    )
    invalid_cells = [*cells]
    invalid_cells[0] = {
        **cells[0],
        "initial_status": "certified",
        "events": {level: {"status": "INIT_UNRESOLVED", "input": None} for level in LEVELS},
    }
    invalid = freeze(invalid_cells)
    with pytest.raises(ValueError, match="certified initial without instance"):
        audit.audit_inputs(store.root, invalid)
    monkeypatch.setattr(audit, "audited_reconstructed", lambda _: observations)
    (paths[0] / "manifest.json").write_bytes(b"changed")
    with pytest.raises(ValueError, match="source manifest hash"):
        audit.audit_inputs(store.root, good)


@pytest.mark.parametrize("target", ["input", "shard", "ancestor"])
def test_audit_rejects_archive_change_during_invocation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    import json

    root = tmp_path / "root"
    root.mkdir()
    directories = {name: root / name for name in ("input", "shard", "ancestor")}
    for path in directories.values():
        path.mkdir()
        (path / "payload.json").write_bytes(b"original")
    (directories["input"] / "manifest.json").write_text(
        json.dumps({"name": "matrix-method-inputs"})
    )
    (directories["ancestor"] / "manifest.json").write_text(json.dumps({"name": "matrix-methods"}))
    (directories["shard"] / "manifest.json").write_text(
        json.dumps(
            {
                "name": "matrix-methods",
                "metadata": {"resume_manifest_sha256": "x"},
                "inputs": ["input", "ancestor"],
            }
        )
    )

    def change(*_: Any) -> tuple[dict[str, Any], dict[str, Case]]:
        (directories[target] / "payload.json").write_bytes(b"modified")
        return {"cells": []}, {}

    monkeypatch.setattr(audit, "_audit_inputs", change)
    monkeypatch.setattr(audit, "audit_shard", lambda *_: ([], []))
    with pytest.raises(ValueError, match="changed during invocation"):
        audit.audit(root, directories["input"], [directories["shard"]])


def test_method_view_reads_captured_bytes_during_transient_original_change(tmp_path: Path) -> None:
    import json

    root = tmp_path / "root"
    source = root / "nested" / "input"
    shard = root / "nested" / "shard"
    for path in (source, shard):
        path.mkdir(parents=True)
        (path / "manifest.json").write_text(json.dumps({"name": "test"}))
        (path / "payload").write_bytes(b"captured")
    with audit._method_view(root, source, [shard]) as (mirror, frozen, frozen_shards):
        original = source / "payload"
        original.write_bytes(b"transient")
        assert (frozen / "payload").read_bytes() == b"captured"
        assert (frozen_shards[0] / "payload").read_bytes() == b"captured"
        assert frozen.relative_to(mirror) == source.relative_to(root)
        original.write_bytes(b"captured")
    assert not mirror.exists()


def test_method_view_detects_mirror_change(tmp_path: Path) -> None:
    import json
    import stat

    root = tmp_path / "root"
    source = root / "input"
    source.mkdir(parents=True)
    (source / "manifest.json").write_text(json.dumps({"name": "test"}))
    (source / "payload").write_bytes(b"captured")
    with pytest.raises(ValueError, match="changed during invocation"):
        with audit._method_view(root, source, []) as (mirror, frozen, _):
            path = frozen / "payload"
            path.chmod(stat.S_IREAD | stat.S_IWRITE)
            path.write_bytes(b"changed")
    assert not mirror.exists()
