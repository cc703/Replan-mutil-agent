"""Tests for the method input reader."""

import hashlib
from types import SimpleNamespace
from pathlib import Path
from typing import cast
from scheduler_core.io.artifacts import Run

import pytest
from experiments.calibration.method_run import _read


def test_input_reader_rejects_tampering(tmp_path: Path) -> None:
    directory = tmp_path / "inputs"
    directory.mkdir()
    (directory / "item.json").write_bytes(b"changed")
    run = SimpleNamespace(dir=tmp_path, manifest=SimpleNamespace(outputs=["inputs/item.json"]))
    link = {"path": "inputs/item.json", "sha256": hashlib.sha256(b"original").hexdigest()}
    with pytest.raises(ValueError, match="hash mismatch"):
        _read(cast(Run, run), link)


def test_run_preserves_original_and_metadata_and_failures(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import json
    from datetime import datetime, timezone
    from pathlib import Path
    from experiments.calibration import method_run
    from experiments.contracts import Case, MethodResult
    from scheduler_core.axis import TimeAxis
    from scheduler_core.io.artifacts import ArtifactStore
    from scheduler_core.io.manifest import GitInfo
    from scheduler_core.models import Device, Instance, ReplanParams, Task

    monkeypatch.setattr(
        "scheduler_core.io.artifacts.git_info", lambda _: GitInfo(commit="a" * 40, dirty=False)
    )
    store = ArtifactStore(tmp_path / "artifacts")
    config = Path("experiments/configs/calibration/methods_v1.yaml").read_bytes()
    source = store.new_run("experiment", "p8-calibration-method-inputs", "test", config=config)
    source.write_json("inputs/index.json", {"cells": []})
    source.finish("completed", outputs=["inputs/index.json"])
    instance = Instance(
        axis=TimeAxis(t0=datetime.now(timezone.utc), horizon_slots=8),
        devices=[Device(id="d", type="t")],
        tasks=[Task(id="a", experiment_id="e", type="t", duration=1, compatible_devices=["d"])],
    )
    case = Case(
        case_id="s-0-u80",
        experiment="e1",
        scale="s",
        seed=0,
        repeat=0,
        factor="method",
        factor_value="default",
        severity="none",
        slot_minutes=5,
        instance=instance,
        base=None,
        events=[],
        context=None,
        params=ReplanParams(total_budget_s=10, num_workers=8),
        metadata={"utilization": 0.8, "deadline_tightness": 0.25},
    )
    original = MethodResult(
        status="no_plan",
        plan=None,
        solver_status="UNKNOWN",
        elapsed_s=1.25,
        extras={"reused_original_result": True},
    )
    jobs = [(case.case_id, case, "cp_sat", original), (case.case_id, case, "edd", None)]
    monkeypatch.setattr(method_run, "jobs_for", lambda _: ({"cells": []}, jobs))
    called = []

    def fail(_case: Case, method: str, _config: object) -> MethodResult:
        called.append(method)
        raise ValueError("synthetic failure")

    monkeypatch.setattr(method_run, "execute_method", fail)
    monkeypatch.setattr("experiments.calibration.method_report.render", lambda *args: [])
    output = method_run.run_methods(store, source.dir)
    index = json.loads((output / "methods/index.json").read_text(encoding="utf-8"))
    records = [
        json.loads((output / entry["path"]).read_text(encoding="utf-8")) for entry in index["rows"]
    ]
    assert called == ["edd"]
    assert records[0]["result"]["elapsed_s"] == 1.25
    assert records[0]["result"]["solver_status"] == "UNKNOWN"
    assert records[1]["result"]["status"] == "error"
    assert json.loads(records[1]["row"]["extra_json"])["case_metadata"] == case.metadata


def test_edd_job_exists_when_first_result_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import hashlib
    from datetime import datetime, timezone
    from pathlib import Path
    from experiments.calibration.method_run import jobs_for
    from experiments.contracts import Case
    from scheduler_core.axis import TimeAxis
    from scheduler_core.io.artifacts import ArtifactStore
    from scheduler_core.io.manifest import GitInfo
    from scheduler_core.models import Device, Instance, ReplanParams, Task

    monkeypatch.setattr(
        "scheduler_core.io.artifacts.git_info", lambda _: GitInfo(commit="a" * 40, dirty=False)
    )
    store = ArtifactStore(tmp_path / "artifacts")
    config = Path("experiments/configs/calibration/methods_v1.yaml").read_bytes()
    run = store.new_run("experiment", "p8-calibration-method-inputs", "test", config=config)
    instance = Instance(
        axis=TimeAxis(t0=datetime.now(timezone.utc), horizon_slots=8),
        devices=[Device(id="d", type="t")],
        tasks=[Task(id="a", experiment_id="e", type="t", duration=1, compatible_devices=["d"])],
    )
    case = Case(
        case_id="s-0-u80",
        experiment="e1",
        scale="s",
        seed=0,
        repeat=0,
        factor="method",
        factor_value="default",
        severity="none",
        slot_minutes=5,
        instance=instance,
        base=None,
        events=[],
        context=None,
        params=ReplanParams(total_budget_s=10, num_workers=8),
        metadata={
            "utilization": 0.8,
            "deadline_tightness": 0.25,
            "source_case_id": "s-0-u80",
            "source_instance_sha256": "0" * 64,
        },
    )
    file = run.write_json(
        "inputs/one.json", {"case": case.model_dump(mode="json"), "first_result": None}
    )
    link = {"path": "inputs/one.json", "sha256": hashlib.sha256(file.read_bytes()).hexdigest()}
    cells = []
    for scale in ("s", "m", "l"):
        for seed in range(3):
            for load, tightness in ((80, 25), (95, 25), (60, 50), (80, 50), (60, 75), (80, 75)):
                case_id = f"{scale}-{seed}-u{load}" + (f"-t{tightness}" if tightness != 25 else "")
                cells.append(
                    {
                        "case_id": case_id,
                        "load": load,
                        "tightness": tightness,
                        "initial": link if case_id == case.case_id else None,
                        "events": {
                            x: {"input": None, "status": "missing"}
                            for x in ("light", "medium", "heavy")
                        },
                    }
                )
    run.write_json("inputs/index.json", {"schema_version": 1, "cells": cells})
    run.finish("completed", outputs=["inputs/index.json", "inputs/one.json"])
    _, jobs = jobs_for(run)
    assert [(job[0], job[2]) for job in jobs] == [("s-0-u80", "edd")]
