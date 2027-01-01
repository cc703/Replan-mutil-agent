from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

from experiments.calibration.matrix_audit import _index, _normalized, audit
from experiments.calibration.matrix_registry import LEVELS, select
from experiments.calibration.matrix_report import ledger


def test_full_ledger_preserves_unseen_and_duplicate_rejection() -> None:
    item = {
        "case_id": "s-3-u60-t25",
        "initial_status": "UNKNOWN",
        "events": dict.fromkeys(LEVELS, "INIT_UNRESOLVED"),
        "source": "audited",
    }
    result = ledger([item])
    assert result["summary"]["cell_denominator"] == 810
    assert result["summary"]["event_denominator"] == 2430
    assert result["summary"]["initial_status"] == {"PENDING": 809, "UNKNOWN": 1}
    assert result["summary"]["event_status"]["PENDING"] == 2427
    with pytest.raises(ValueError, match="duplicate"):
        ledger([item, item])
    with pytest.raises(ValueError, match="missing event"):
        ledger([{**item, "events": {"light": "UNKNOWN"}}])


def test_exact_shard_index_rejects_missing_wrong_duplicate_and_paths() -> None:
    selected = select("C0")
    cells = []
    for item in selected:
        cid = item["case_id"]
        cells.append(
            {
                "case_id": cid,
                **{
                    kind: {"path": f"coverage/{kind}s/{cid}.json", "sha256": "abc"}
                    for kind in ("cell", "outcome")
                },
            }
        )
    index: dict[str, Any] = {"schema_version": 1, "cells": cells}
    _index(index, selected)
    missing = deepcopy(index)
    missing["cells"].pop()
    duplicate = deepcopy(index)
    duplicate["cells"][1] = duplicate["cells"][0]
    path = deepcopy(index)
    path["cells"][0]["cell"]["path"] = "../other.json"
    for broken in (missing, duplicate, path):
        with pytest.raises(ValueError):
            _index(broken, selected)


def test_normalization_is_limited_to_skill_sets() -> None:
    first: dict[str, Any] = {
        "cell": {
            "instance": {
                "persons": [{"skills": ["b", "a"]}],
                "tasks": [{"id": 1, "required_skills": []}, {"id": 2, "required_skills": []}],
            }
        }
    }
    second: dict[str, Any] = {
        "cell": {
            "instance": {
                "persons": [{"skills": ["a", "b"]}],
                "tasks": [{"id": 1, "required_skills": []}, {"id": 2, "required_skills": []}],
            }
        }
    }
    assert _normalized(first) == _normalized(second)
    second["cell"]["instance"]["tasks"].reverse()
    assert _normalized(first) != _normalized(second)
    assert first["cell"]["instance"]["persons"][0]["skills"] == ["b", "a"]


def test_public_audit_rejects_unverified_source_cache() -> None:
    with pytest.raises(TypeError, match="source_cache"):
        audit(Path("unused"), Path("unused"), source_cache=({}, {}))  # type: ignore[call-arg]


def test_coverage_view_binds_ancestor_and_current_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from experiments.calibration.matrix_audit import _coverage_view
    from scheduler_core.io.artifacts import ArtifactStore
    from scheduler_core.io.manifest import GitInfo

    monkeypatch.setattr(
        "scheduler_core.io.artifacts.git_info", lambda _: GitInfo(commit="a" * 40, dirty=True)
    )
    store = ArtifactStore(tmp_path)
    prior = store.new_run("experiment", "matrix-calibration", "prior", config=b"cfg")
    prior.write_json("coverage/index.json", {"test": 1})
    prior.finish("partial", outputs=["coverage/index.json"])
    child = store.new_run(
        "experiment",
        "matrix-calibration",
        "child",
        config=b"cfg",
        metadata={"resume_run_path": str(prior.dir)},
    )
    child.write_json("coverage/index.json", {"test": 2})
    child.finish("completed", outputs=["coverage/index.json"])
    for path in [prior.dir, child.dir]:
        target = path / "coverage/index.json"
        original = target.read_bytes()
        target.chmod(0o666)
        with _coverage_view(store.root, child.dir) as (mirror, shard):
            assert shard == mirror / child.dir.relative_to(store.root)
            target.write_bytes(b"{}")
            assert (mirror / target.relative_to(store.root)).read_bytes() == original
            target.write_bytes(original)
        assert not mirror.exists()
        with pytest.raises(ValueError, match="archive changed"):
            with _coverage_view(store.root, child.dir):
                target.write_bytes(b"{}")
        target.write_bytes(original)
        with pytest.raises(ValueError, match="archive changed"):
            with _coverage_view(store.root, child.dir):
                (path / "unexpected.json").write_bytes(b"{}")
        (path / "unexpected.json").unlink()
