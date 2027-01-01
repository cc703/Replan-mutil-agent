"""Coverage and integrity tests for versioned method inputs."""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest
import yaml
from experiments.calibration import matrix_inputs
from scheduler_core.axis import TimeAxis
from scheduler_core.io.artifacts import ArtifactStore
from scheduler_core.io.manifest import GitInfo
from scheduler_core.models import Device, Instance, Task


def _complete_matrix(item: dict[str, Any]) -> list[dict[str, Any]]:
    from experiments.calibration.matrix_registry import registry

    result = [item]
    for coordinate in registry():
        if coordinate["case_id"] != item["case_id"]:
            result.append(
                {
                    "case_id": coordinate["case_id"],
                    "initial_status": "BUDGET_EXHAUSTED",
                    "instance": None,
                    "baseline": None,
                    "initial_now": None,
                    "events": {
                        level: {"status": "BUDGET_EXHAUSTED", "event": None, "now": None}
                        for level in ("light", "medium", "heavy")
                    },
                }
            )
    return result


def test_nested_rebuilt_sources_and_sibling_shard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from experiments.calibration import matrix_audit_inputs, matrix_method_audit
    from scheduler_core.io.errors import UnsafePathError

    monkeypatch.setattr(
        "scheduler_core.io.artifacts.git_info", lambda _: GitInfo(commit="b" * 40, dirty=True)
    )
    store = ArtifactStore(tmp_path / "artifacts")
    old_root = store.root / "tmp" / "clean-p8" / "artifacts"
    config = {"root": str(old_root)}
    for key in ("s0_cases", "s0_certified", "s1", "s2"):
        path = old_root / "runs" / "experiment" / key
        path.mkdir(parents=True)
        (path / "manifest.json").write_text(key)
        config[key] = str(path)
    fragment = store.root / "runs" / "experiment" / "new"
    fragment.mkdir(parents=True)
    (fragment / "manifest.json").write_text("new")
    source = tmp_path / "sources.yaml"
    source.write_text(yaml.safe_dump(config))
    observed = _complete_matrix(
        {
            "case_id": "s-0-u60-t25",
            "initial_status": "INIT_PROVEN_INFEASIBLE",
            "instance": None,
            "baseline": None,
            "events": {
                level: {"status": "NOT_APPLICABLE_INIT", "event": None}
                for level in ("light", "medium", "heavy")
            },
        }
    )

    def audited(path: Path, root: Path, shards: list[Path]) -> list[dict[str, Any]]:
        assert path.read_bytes() == source.read_bytes()
        assert root == store.root and shards == [fragment]
        return observed

    monkeypatch.setattr(matrix_audit_inputs, "audited_matrix_inputs", audited)
    monkeypatch.setattr(matrix_method_audit, "audited_matrix_inputs", audited)
    output = matrix_inputs.export(store, source, [fragment])
    index, cases = matrix_method_audit.audit_inputs(store.root, output)
    assert not cases
    assert index["sources"][0]["run"] == "tmp/clean-p8/artifacts/runs/experiment/s0_cases"
    assert index["sources"][-1]["run"] == "runs/experiment/new"

    def change_after_read(path: Path, root: Path, shards: list[Path]) -> list[dict[str, Any]]:
        result = audited(path, root, shards)
        (fragment / "extra.json").write_text("{}")
        return result

    with monkeypatch.context() as changed:
        changed.setattr(matrix_audit_inputs, "audited_matrix_inputs", change_after_read)
        with pytest.raises(ValueError, match="archive changed"):
            matrix_inputs.export(store, source, [fragment])
    (fragment / "extra.json").unlink()
    with pytest.raises(ValueError, match="duplicate source"):
        matrix_inputs.export(store, source, [fragment, fragment])
    with pytest.raises((ValueError, UnsafePathError)):
        matrix_inputs.source_paths_in_store(store.root, {**config, "s2": str(fragment)})
    with pytest.raises((ValueError, UnsafePathError)):
        matrix_inputs.source_paths_in_store(store.root, {**config, "root": str(tmp_path)})
    with pytest.raises((ValueError, UnsafePathError)):
        matrix_inputs.source_paths_in_store(
            store.root, {**config, "s2": str(old_root / ".." / "x")}
        )


def test_export_freezes_only_audited_physical_input_and_preserves_gaps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from experiments.calibration import matrix_audit_inputs

    monkeypatch.setattr(
        "scheduler_core.io.artifacts.git_info", lambda _: GitInfo(commit="a" * 40, dirty=True)
    )
    store = ArtifactStore(tmp_path / "artifacts")
    paths = {}
    for key in ("s0_cases", "s0_certified", "s1", "s2"):
        path = store.root / key
        path.mkdir()
        (path / "manifest.json").write_text(key)
        paths[key] = str(path)
    source = tmp_path / "sources.yaml"
    source.write_text(yaml.safe_dump({"root": str(store.root), **paths}))
    instance = Instance(
        axis=TimeAxis(t0=datetime.now(timezone.utc), horizon_slots=8),
        devices=[Device(id="d", type="t")],
        tasks=[Task(id="a", experiment_id="e", type="t", duration=1, compatible_devices=["d"])],
    )
    item = {
        "case_id": "s-3-u60-t25",
        "initial_status": "UNKNOWN",
        "instance": instance.model_dump(mode="json"),
        "baseline": None,
        "initial_now": instance.now,
        "events": {
            level: {"status": "NO_WITNESS", "event": None, "now": None}
            for level in ("light", "medium", "heavy")
        },
    }
    monkeypatch.setattr(
        matrix_audit_inputs, "audited_reconstructed", lambda _: _complete_matrix(item)
    )
    output = matrix_inputs.export(store, source, [])
    index = json.loads((output / "inputs/index.json").read_text(encoding="utf-8"))
    assert len(index["cells"]) == 810
    cell = next(x for x in index["cells"] if x["case_id"] == item["case_id"])
    data = (output / cell["initial"]["path"]).read_text(encoding="utf-8")
    assert "witness" not in data.lower() and "alternate" not in data.lower()
    assert cell["initial_status"] == "UNKNOWN"
    assert len([x for x in index["cells"] if x["initial"]]) == 1
    from scheduler_core.io.artifacts import Run
    from experiments.calibration.matrix_methods import jobs_for, parse_config

    _, jobs = jobs_for(
        Run(store.root, output),
        parse_config(
            Path("experiments/configs/calibration/matrix_methods_seed3.yaml").read_bytes()
        ),
    )
    assert len(jobs) == 6 and {job[2] for job in jobs} == {"cp_sat", "edd"}
    assert all(x["input"] is None for x in cell["events"].values())


def test_rejects_changed_input_hash(tmp_path: Path) -> None:
    from types import SimpleNamespace
    from typing import cast
    from scheduler_core.io.artifacts import Run

    file = tmp_path / "x.json"
    file.write_bytes(b"changed")
    run = cast(Run, SimpleNamespace(dir=tmp_path, manifest=SimpleNamespace(outputs=["x.json"])))
    with pytest.raises(ValueError, match="hash mismatch"):
        matrix_inputs.read_link(run, {"path": "x.json", "sha256": matrix_inputs.sha(b"original")})


def test_accepted_event_exports_fixed_baseline_and_three_paired_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from experiments.calibration import matrix_audit_inputs
    from experiments.calibration.matrix_methods import jobs_for, parse_config
    from scheduler_core.io.artifacts import Run
    from scheduler_core.models import Assignment, DeviceOutage, Plan

    monkeypatch.setattr(
        "scheduler_core.io.artifacts.git_info", lambda _: GitInfo(commit="a" * 40, dirty=True)
    )
    store = ArtifactStore(tmp_path / "artifacts")
    paths = {}
    for key in ("s0_cases", "s0_certified", "s1", "s2"):
        path = store.root / key
        path.mkdir()
        (path / "manifest.json").write_text(key)
        paths[key] = str(path)
    source = tmp_path / "sources.yaml"
    source.write_text(yaml.safe_dump({"root": str(store.root), **paths}))
    instance = Instance(
        axis=TimeAxis(t0=datetime.now(timezone.utc), horizon_slots=8),
        devices=[Device(id="d", type="t")],
        tasks=[Task(id="a", experiment_id="e", type="t", duration=1, compatible_devices=["d"])],
    )
    baseline = Plan(
        id="base", assignments={"a": Assignment(task_id="a", device_id="d", start=2, end=3)}
    )
    outage = DeviceOutage(device_id="d", start=2, end=3)
    events: dict[str, dict[str, Any]] = {
        level: {"status": "NO_WITNESS", "event": None, "now": None}
        for level in ("light", "medium", "heavy")
    }
    events["light"] = {
        "status": "ACCEPTED",
        "event": outage.model_dump(mode="json"),
        "now": instance.now,
    }
    item = {
        "case_id": "s-3-u60-t25",
        "initial_status": "certified",
        "instance": instance.model_dump(mode="json"),
        "baseline": baseline.model_dump(mode="json"),
        "initial_now": instance.now,
        "events": events,
    }
    monkeypatch.setattr(
        matrix_audit_inputs, "audited_reconstructed", lambda _: _complete_matrix(item)
    )
    output = matrix_inputs.export(store, source, [])
    _, jobs = jobs_for(
        Run(store.root, output),
        parse_config(
            Path("experiments/configs/calibration/matrix_methods_seed3.yaml").read_bytes()
        ),
    )
    assert len(jobs) == 15
    event_jobs = [(case, method) for _, case, method in jobs if case.experiment == "e2"]
    assert len(event_jobs) == 9 and all(case.base == baseline for case, _ in event_jobs)
    for repeat in range(3):
        cases = [(case, method) for case, method in event_jobs if case.repeat == repeat]
        assert {method for _, method in cases} == {"b2", "b3", "m"}
        assert {case.params.seed for case, _ in cases} == {3 + repeat}
        assert len({case.metadata["frozen_input_sha256"] for case, _ in cases}) == 1


@pytest.mark.parametrize("defect", ["missing", "initial", "event"])
def test_export_rejects_incomplete_audited_matrix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, defect: str
) -> None:
    from experiments.calibration import matrix_audit_inputs
    from experiments.calibration.matrix_registry import registry

    store = ArtifactStore(tmp_path / "artifacts")
    paths = {}
    for key in ("s0_cases", "s0_certified", "s1", "s2"):
        path = store.root / key
        path.mkdir()
        (path / "manifest.json").write_text(key)
        paths[key] = str(path)
    source = tmp_path / "sources.yaml"
    source.write_text(yaml.safe_dump({"root": str(store.root), **paths}))
    item = {
        "case_id": registry()[0]["case_id"],
        "initial_status": "UNKNOWN",
        "instance": None,
        "baseline": None,
        "initial_now": None,
        "events": {
            level: {"status": "NO_WITNESS", "event": None, "now": None}
            for level in ("light", "medium", "heavy")
        },
    }
    observations = _complete_matrix(item)
    if defect == "missing":
        observations.pop()
    elif defect == "initial":
        observations[-1]["initial_status"] = "PENDING"
    else:
        observations[-1]["events"]["heavy"]["status"] = "PENDING"
    monkeypatch.setattr(matrix_audit_inputs, "audited_reconstructed", lambda _: observations)
    with pytest.raises(ValueError, match="complete matrix|pending"):
        matrix_inputs.export(store, source, [])
