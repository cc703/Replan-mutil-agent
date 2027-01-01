"""Batch selection, sequencing, and failure behavior without running solvers."""

from pathlib import Path

import pytest
import yaml

from experiments.calibration import matrix_batch
from experiments.calibration.matrix_config import EXPECTED


def _config(path: Path, seed: int, batch: str = "C3") -> Path:
    path.write_text(
        yaml.safe_dump(
            {
                **EXPECTED,
                "batch": batch,
                "scale": "S" if batch == "C3" else None,
                "first_seed": seed if batch == "C3" else None,
            }
        )
    )
    return path


def test_order_one_session_and_per_shard_audit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    configs = [_config(tmp_path / "a.yaml", 6), _config(tmp_path / "b.yaml", 9)]
    calls: list[str] = []

    class Session:
        paths: dict[str, Path] = {}
        hashes: dict[str, str] = {}

        def __init__(self, _: Path) -> None:
            calls.append("sources")

        def verify(self) -> None:
            calls.append("verify")

        def finish(self) -> None:
            self.verify()

        def indexes(self) -> dict[str, object]:
            return {}

    def build(path: Path, _: Path, **kwargs: object) -> Path:
        calls.append("build:" + path.name)
        run_path = tmp_path / path.stem
        callback = kwargs["on_start"]
        assert callable(callback)
        callback(run_path)
        return run_path

    def audit(_: Path, coverage: Path, *args: object) -> dict[str, str]:
        calls.append("audit:" + coverage.name)
        return {"status": "ok"}

    monkeypatch.setattr(matrix_batch, "_SourceSession", Session)
    monkeypatch.setattr(matrix_batch, "_build", build)
    monkeypatch.setattr(matrix_batch, "_audit", audit)
    assert matrix_batch.run(tmp_path / "sources", configs, root=tmp_path) == [
        tmp_path / "a",
        tmp_path / "b",
    ]
    assert [c for c in calls if c != "verify"] == [
        "sources",
        "build:a.yaml",
        "audit:a",
        "build:b.yaml",
        "audit:b",
    ]
    out = capsys.readouterr().out
    assert out.count('"stage": "build_started"') == 2
    assert out.count('"stage": "audited"') == 2


def test_invalid_or_overlapping_rejected_before_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    a = _config(tmp_path / "a.yaml", 6)
    duplicate = _config(tmp_path / "duplicate.yaml", 6)
    other = _config(tmp_path / "other.yaml", 0, "C1")
    monkeypatch.setattr(matrix_batch, "_SourceSession", lambda _: pytest.fail("must not audit"))
    with pytest.raises(ValueError, match="overlapping"):
        matrix_batch.run(tmp_path / "sources", [a, duplicate])
    with pytest.raises(ValueError, match="only C3"):
        matrix_batch.run(tmp_path / "sources", [other])
