"""Audit boundary checks using temporary ArtifactStore runs."""

import hashlib
import json
from pathlib import Path
from typing import Literal

import pytest

from experiments.calibration.audit import (
    NAME,
    check_instance_bytes,
    check_provenance,
    expected_outputs,
    open_run,
    read_json,
)
from experiments.calibration.construct import reconstruct
from experiments.calibration.records import check_record
from experiments.contracts import Case, MethodResult
from experiments.metrics import measure
from scheduler_core.io.artifacts import ArtifactStore
from scheduler_core.io.errors import ArtifactError, UnsafePathError
from scheduler_core.io.manifest import GitInfo
from scheduler_core.models import ReplanParams


def make_run(
    root: Path,
    kind: str,
    source: Path | None = None,
    *,
    commit: str = "1234567",
    status: Literal["completed", "failed", "partial"] | None = None,
) -> Path:
    script = "pilot.py" if kind == "construct" else "methods.py"
    content = (
        "# construct\n"
        if source is None
        else f"from pathlib import Path\nsrc=Path({str(source)!r})\n"
    )
    metadata = {"script_sha256": hashlib.sha256(content.encode()).hexdigest()}
    run = ArtifactStore(root).new_run(
        "experiment",
        NAME,
        kind,
        config="test: true\n",
        seeds=[0],
        metadata=metadata,
        git=GitInfo(commit=commit, dirty=False),
    )
    for name in expected_outputs(kind):
        run.path(name).write_bytes((content if name == script else "{}\n").encode("utf-8"))
    run.finish(
        status or ("partial" if kind == "construct" else "completed"),
        outputs=sorted(expected_outputs(kind)),
    )
    return run.dir


def test_runs_and_archived_source(tmp_path: Path) -> None:
    root = tmp_path / "artifacts"
    cases = make_run(root, "construct")
    methods = make_run(root, "methods", cases)
    open_run(root, cases, "construct")
    open_run(root, methods, "methods")
    check_provenance(root, cases, methods)
    other = make_run(root, "construct")
    with pytest.raises(ValueError, match="does not match"):
        check_provenance(root, other, methods)
    redirected = make_run(root, "methods", other)
    open_run(root, redirected, "methods")
    with pytest.raises(ValueError, match="does not match"):
        check_provenance(root, cases, redirected)
    wrong_git = make_run(root, "methods", cases, commit="abcdef0")
    with pytest.raises(ValueError, match="commits differ"):
        check_provenance(root, cases, wrong_git)


def test_status_coverage_and_root(tmp_path: Path) -> None:
    root = tmp_path / "artifacts"
    bad = make_run(root, "construct", status="completed")
    with pytest.raises(ValueError, match="manifest or coverage"):
        open_run(root, bad, "construct")
    cases = make_run(root, "construct")
    (cases / "l-evidence.json").chmod(0o666)
    (cases / "l-evidence.json").unlink()
    with pytest.raises(ArtifactError):
        open_run(root, cases, "construct")
    with pytest.raises(UnsafePathError):
        open_run(root, tmp_path, "construct")


def test_exact_instance_bytes(tmp_path: Path) -> None:
    instance, _, _ = reconstruct("S")
    path = tmp_path / "s-instance.json"
    data = (
        json.dumps(instance.model_dump(mode="json"), ensure_ascii=False, allow_nan=False, indent=2)
        + "\n"
    ).encode("utf-8")
    path.write_bytes(data)
    check_instance_bytes(path, instance)
    path.write_bytes(data + b" ")
    with pytest.raises(ValueError, match="byte mismatch"):
        check_instance_bytes(path, instance)


def test_record_tamper_and_nonfinite(tmp_path: Path) -> None:
    instance, plan, _ = reconstruct("S")
    case = Case(
        case_id="s",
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
        params=ReplanParams(),
    )
    result = MethodResult(status="ok", plan=plan)
    row = measure(case, "edd", result)
    data = {
        "case": case.model_dump(mode="json"),
        "result": result.model_dump(mode="json"),
        "row": row.model_dump(mode="json"),
    }
    check_record(data)
    data["row"]["tardiness"] = 123456
    with pytest.raises(ValueError, match="record mismatch"):
        check_record(data)
    data["row"] = measure(case, "edd", result, source="stub").model_dump(mode="json")
    with pytest.raises(ValueError, match="source must be offline"):
        check_record(data)
    (tmp_path / "bad.json").write_text('{"value": NaN}', encoding="utf-8")
    with pytest.raises(ValueError, match="invalid JSON constant"):
        read_json(tmp_path, "bad.json")
