"""The private source session binds the files that are consumed."""

import hashlib
from pathlib import Path

import pytest
import yaml

from experiments.calibration import matrix_records
from experiments.calibration.matrix_source_session import _SourceSession, _capture, _mirror


def _sources(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    paths = {key: tmp_path / key for key in ("s0_cases", "s0_certified", "s1", "s2")}
    for path in paths.values():
        path.mkdir()
        (path / "manifest.json").write_text("{}")
        (path / "evidence.json").write_text('{"value": 1}')
    source = tmp_path / "sources.yaml"
    source.write_text(
        yaml.safe_dump({"root": str(tmp_path), **{k: str(v) for k, v in paths.items()}})
    )
    monkeypatch.setattr(matrix_records, "_audit_sources", lambda _: {})
    return source


def test_captured_objects_are_isolated_and_every_file_is_bound(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _sources(tmp_path, monkeypatch)
    session = _SourceSession(source)
    first = session.read("s1", "evidence.json")
    first["value"] = 99
    assert session.read("s1", "evidence.json") == {"value": 1}
    digest = hashlib.sha256(b'{"value": 1}').hexdigest()
    assert session.read("s1", "evidence.json", digest) == {"value": 1}
    (tmp_path / "s1" / "evidence.json").write_text('{"value": 2}')
    with pytest.raises(ValueError, match="source archive changed"):
        session.verify()
    assert session.read("s1", "evidence.json") == {"value": 1}


def test_added_file_and_changes_during_audit_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _sources(tmp_path, monkeypatch)
    session = _SourceSession(source)
    (tmp_path / "s2" / "added.json").write_text("{}")
    with pytest.raises(ValueError, match="source archive changed"):
        session.verify()
    (tmp_path / "s2" / "added.json").unlink()
    original = matrix_records._audit_sources

    def mutate(paths: dict[str, Path]) -> dict[str, object]:
        result = original(paths)
        (tmp_path / "s1" / "evidence.json").write_text("{}")
        return result

    monkeypatch.setattr(matrix_records, "_audit_sources", mutate)
    with pytest.raises(ValueError, match="source archive changed"):
        _SourceSession(source)


def test_mirror_preserves_relative_paths_and_exact_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _sources(tmp_path, monkeypatch)
    paths = {k: Path(v) for k, v in yaml.safe_load(source.read_bytes()).items()}
    keys = ("s0_cases", "s0_certified", "s1", "s2")
    files = {key: _capture(paths[key]) for key in keys}
    with _mirror(paths, files) as mirror:
        for key in keys:
            assert mirror[key].relative_to(mirror["root"]) == paths[key].relative_to(paths["root"])
            assert _capture(mirror[key]) == files[key]
        mirror_root = mirror["root"]
    assert not mirror_root.exists()


def test_session_audits_mirror_and_detects_mirror_tampering(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _sources(tmp_path, monkeypatch)
    paths = {k: Path(v) for k, v in yaml.safe_load(source.read_bytes()).items()}
    calls = []

    def audit(mirror: dict[str, Path]) -> dict[str, str]:
        calls.append(mirror["root"])
        assert mirror["root"] != paths["root"]
        assert (mirror["s1"] / "evidence.json").read_bytes() == b'{"value": 1}'
        return {"s1": "digest"}

    monkeypatch.setattr(matrix_records, "_audit_sources", audit)
    session = _SourceSession.from_paths(paths)
    assert session.paths == paths
    assert session.hashes == {"s1": "digest"}
    assert len(calls) == 1
    with pytest.raises(ValueError, match="source mirror changed"):
        with session.mirror_paths() as mirror:
            target = mirror["s1"] / "evidence.json"
            target.chmod(0o666)
            target.write_bytes(b"{}")


def test_strict_json_and_source_file_binding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _sources(tmp_path, monkeypatch)
    (tmp_path / "s1" / "evidence.json").write_text('{"a": 1, "a": 2}')
    session = _SourceSession(source)
    with pytest.raises(ValueError, match="duplicate"):
        session.read("s1", "evidence.json")
    source.write_text(source.read_text() + "\n")
    with pytest.raises(ValueError, match="sources file changed"):
        session.verify()


def test_mirror_changed_during_audit_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _sources(tmp_path, monkeypatch)

    def mutate(mirror: dict[str, Path]) -> dict[str, object]:
        (mirror["s1"] / "unexpected.json").write_text("{}")
        return {}

    monkeypatch.setattr(matrix_records, "_audit_sources", mutate)
    with pytest.raises(ValueError, match="source mirror changed"):
        _SourceSession(source)
    assert not (tmp_path / "s1" / "unexpected.json").exists()


def test_prior_shard_cannot_change_after_next_shard_starts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from experiments.calibration.matrix_source_session import _capture

    session = _SourceSession(_sources(tmp_path, monkeypatch))
    first = tmp_path / "first"
    second = tmp_path / "second"
    for path in (first, second):
        path.mkdir()
        (path / "manifest.json").write_bytes(b"{}")
        (path / "outcome.json").write_bytes(b"1234")
        session.bind_coverage(path, _capture(path))
    session.finish()
    (first / "outcome.json").write_bytes(b"4321")
    with pytest.raises(ValueError, match="changed between reads"):
        session.finish()
