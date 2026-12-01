"""Build run tests use only a temporary ArtifactStore."""

import hashlib
import json
from pathlib import Path

import pytest
from scheduler_core.io.manifest import GitInfo

from experiments.calibration.s0_build import build

CONFIG = Path("experiments/configs/calibration/s0_v1.yaml")


def test_dry_run_creates_no_run(tmp_path: Path, capsys: object) -> None:
    assert build(CONFIG, dry_run=True, root=tmp_path / "artifacts") is None
    assert not (tmp_path / "artifacts").exists()


def test_build_index_and_provenance(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "scheduler_core.io.artifacts.git_info", lambda root: GitInfo(commit="a" * 40, dirty=False)
    )
    run = build(CONFIG, root=tmp_path / "artifacts")
    assert run is not None
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "completed"
    assert (
        hashlib.sha256((run / "config.yaml").read_bytes()).hexdigest() == manifest["config_sha256"]
    )
    index = json.loads((run / "cases/index.json").read_text(encoding="utf-8"))
    assert len(index["cases"]) == 36
    assert len({item["case_id"] for item in index["cases"]}) == 36
    assert len(index["diagnostics"]) == 3
    for item in index["cases"]:
        data = (run / item["path"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == item["sha256"]
        record = json.loads(data)
        assert record["status"] == item["status"] == "ACCEPTED"
        source = record["provenance"]["source"]
        assert hashlib.sha256((run / source["path"]).read_bytes()).hexdigest() == source["sha256"]


def test_budget_exhaustion_keeps_all_cells(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from datetime import datetime, timedelta, timezone
    import experiments.calibration.s0_build as module

    class ExpiredClock(datetime):
        @classmethod
        def now(cls, tz: object = None) -> "ExpiredClock":
            return cls.fromtimestamp(
                (datetime.now(timezone.utc) + timedelta(days=1)).timestamp(), timezone.utc
            )

    monkeypatch.setattr(
        "scheduler_core.io.artifacts.git_info", lambda root: GitInfo(commit="a" * 40, dirty=False)
    )
    monkeypatch.setattr(module, "datetime", ExpiredClock)
    run = build(CONFIG, root=tmp_path / "artifacts")
    assert run is not None
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    index = json.loads((run / "cases/index.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "partial"
    assert len(index["cases"]) == 36
    for item in index["cases"]:
        record = json.loads((run / item["path"]).read_text(encoding="utf-8"))
        assert record["reason"] == "BUDGET_EXHAUSTED"


def test_cli_dry_run(tmp_path: Path) -> None:
    import os
    import subprocess
    import sys

    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join([str(Path.cwd()), str(Path.cwd() / "src")])
    command = [
        sys.executable,
        "-m",
        "experiments.calibration.s0_build",
        "--config",
        str(CONFIG.resolve()),
        "--dry-run",
    ]
    result = subprocess.run(
        command, cwd=tmp_path, env=env, capture_output=True, text=True, check=True
    )
    assert "36 preregistered cells" in result.stdout
    assert not list(tmp_path.iterdir())
