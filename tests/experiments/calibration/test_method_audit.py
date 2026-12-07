"""Audit rejects unregistered and modified archived evidence."""

import hashlib
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest

from experiments.calibration import method_audit
from experiments.calibration.method_audit import _linked
from scheduler_core.io.errors import UnsafePathError
from scheduler_core.io.artifacts import Run


def test_link_requires_registered_unchanged_bytes(tmp_path: Path) -> None:
    payload = b'{"status":"no_plan"}'
    path = tmp_path / "row.json"
    path.write_bytes(payload)
    link = {"path": "row.json", "sha256": hashlib.sha256(payload).hexdigest()}
    run = SimpleNamespace(dir=tmp_path, manifest=SimpleNamespace(outputs=["row.json"]))
    assert _linked(cast(Run, run), link) == {"status": "no_plan"}
    path.write_bytes(b'{"status":"ok"}')
    with pytest.raises(ValueError, match="hash mismatch"):
        _linked(cast(Run, run), link)
    run.manifest.outputs = []
    with pytest.raises(ValueError, match="unregistered"):
        _linked(cast(Run, run), link)


def test_link_rejects_directory_escape(tmp_path: Path) -> None:
    run = SimpleNamespace(dir=tmp_path, manifest=SimpleNamespace(outputs=["../secret.json"]))
    with pytest.raises(UnsafePathError):
        _linked(cast(Run, run), {"path": "../secret.json", "sha256": "0" * 64})


def test_duplicate_coverage_identity_rejected_before_jobs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(method_audit, "Run", lambda *args: object())
    monkeypatch.setattr(
        method_audit,
        "read_json",
        lambda *args: {"schema_version": 1, "cells": [{"case_id": "same"}] * 54},
    )
    monkeypatch.setattr(method_audit, "read_evidence", lambda *args: {"cells": [{}] * 27})
    with pytest.raises(ValueError, match="duplicate source cells"):
        method_audit.source_jobs(tmp_path, tmp_path / "s1", tmp_path / "s2", tmp_path / "inputs")
