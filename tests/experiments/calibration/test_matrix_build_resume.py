from typing import Any, cast
from pathlib import Path

import pytest


@pytest.mark.parametrize("scale", ["S", "M", "L"])
@pytest.mark.parametrize("seed", [0, 1, 2])
def test_old_seed_builders_match(scale: str, seed: int) -> None:
    from experiments.calibration.matrix_cells import base_cell, make_donor
    from experiments.calibration.s0_config import load_config
    from experiments.calibration.s0_construct import build_s0_case
    from experiments.calibration.s1_cells import build_cell
    from experiments.calibration.s1_config import load_config as load_s1

    donor = make_donor(scale, seed)
    assert donor == build_s0_case(
        scale, seed, "R3", load_config(Path("experiments/configs/calibration/s0_v1.yaml"))
    )
    for load in (80, 95):
        assert base_cell(donor, load) == build_cell(
            donor, load, load_s1(Path("experiments/configs/calibration/s1_v1.yaml"))
        )


def test_resume_preserves_initial_and_finished_events(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import json
    import experiments.calibration.matrix_build as builder
    import experiments.calibration.matrix_audit as auditor

    sources = Path("experiments/configs/calibration/matrix_sources.yaml")
    config = Path("experiments/configs/calibration/matrix_c0.yaml")
    paths, hashes, indexes = synthetic_sources(tmp_path)
    monkeypatch.setattr(builder, "load_sources", lambda _: (paths, hashes))
    from types import SimpleNamespace

    monkeypatch.setattr(auditor, "_audit_bound", lambda *args: {})
    monkeypatch.setattr(auditor, "_sources", lambda *args: SimpleNamespace(verify=lambda: None))
    monkeypatch.setattr(
        builder,
        "certify_baseline",
        lambda instance, plans, *args: {
            "status": "certified",
            "result": {"plan": plans[0].model_dump(mode="json")},
            "validation": None,
        },
    )
    monkeypatch.setattr(
        builder,
        "certify",
        lambda cell, base, level, deadline: {
            "status": "BUDGET_EXHAUSTED" if level == "heavy" else "FROZEN",
            "marker": level,
        },
    )
    first = builder.build(config, sources, root=tmp_path)
    assert first is not None
    old_index = json.loads((first / "coverage/index.json").read_bytes())

    def forbidden(*args: Any) -> None:
        raise AssertionError("frozen initial was solved again")

    monkeypatch.setattr(builder, "certify_baseline", forbidden)
    monkeypatch.setattr(
        builder, "certify", lambda cell, base, level, deadline: {"status": "NEW", "marker": level}
    )
    second = builder.build(config, sources, root=tmp_path, resume_run=first)
    assert second is not None
    new_index = json.loads((second / "coverage/index.json").read_bytes())
    assert first != second
    for old, new in zip(old_index["cells"], new_index["cells"], strict=True):
        before = json.loads((first / old["outcome"]["path"]).read_bytes())
        after = json.loads((second / new["outcome"]["path"]).read_bytes())
        assert before["initial"] == after["initial"]
        if before["initial"]["status"] == "certified":
            assert before["events"]["light"] == after["events"]["light"]
            assert after["events"]["heavy"]["status"] == "NEW"
    meta = json.loads((second / "manifest.json").read_bytes())["metadata"]
    assert meta["resume_run_path"] == str(first)
    assert json.loads((second / "coverage/resume.json").read_bytes())["cells"] == old_index["cells"]
    with pytest.raises(ValueError, match="partial"):
        builder.build(config, sources, root=tmp_path, resume_run=second)
    old_cell = first / old_index["cells"][0]["cell"]["path"]
    old_cell.chmod(0o666)
    old_cell.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="hash mismatch"):
        builder.build(config, sources, root=tmp_path, resume_run=first)


def test_unregistered_numeric_types_rejected() -> None:
    from experiments.calibration.matrix_registry import cell_id, select

    with pytest.raises(ValueError):
        select("C3", "S", cast(Any, 6.0))
    with pytest.raises(ValueError):
        cell_id("S", 0, cast(Any, 60.0), 25)


def test_partial_resume_passes_independent_chain_audit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import json
    from datetime import datetime, timedelta, timezone

    import experiments.calibration.matrix_audit as auditor
    import experiments.calibration.matrix_build as builder

    sources = Path("experiments/configs/calibration/matrix_sources.yaml")
    config = Path("experiments/configs/calibration/matrix_c0.yaml")
    paths, hashes, indexes = synthetic_sources(tmp_path)
    monkeypatch.setattr(builder, "load_sources", lambda _: (paths, hashes))
    from experiments.calibration.s1_records import read_evidence
    from scheduler_core.io.artifacts import Run

    class FixtureSession:
        def indexes(self) -> dict[str, Any]:
            return indexes

        def read(self, archive: str, name: str, sha: str) -> Any:
            return read_evidence(Run(paths["root"], paths[archive]), name, sha)

        def verify(self) -> None:
            pass

    monkeypatch.setattr(auditor, "_sources", lambda *args: FixtureSession())

    class Expired(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> "Expired":
            return cls.fromtimestamp(
                (datetime.now(timezone.utc) + timedelta(days=1)).timestamp(), tz or timezone.utc
            )

    monkeypatch.setattr(builder, "datetime", Expired)
    first = builder.build(config, sources, root=tmp_path)
    second = builder.build(config, sources, root=tmp_path, resume_run=first)
    assert second is not None
    result = auditor.audit(tmp_path, second)
    assert result["cells"] == 18
    assert json.loads((second / "manifest.json").read_bytes())["status"] == "partial"


def synthetic_sources(tmp_path: Path) -> tuple[dict[str, Path], dict[str, str], dict[str, Any]]:
    """Create local source-shaped evidence; it is not an audited research archive."""
    from experiments.calibration.matrix_cells import base_cell, make_donor
    from experiments.calibration.matrix_registry import LEVELS
    from experiments.calibration.s1_records import sha256_file
    from scheduler_core.io.artifacts import ArtifactStore

    store = ArtifactStore(tmp_path / "source-artifacts")
    paths = {"root": store.root}
    indexes: dict[str, Any] = {}
    for name in ("s0_cases", "s0_certified", "s1", "s2"):
        run = store.new_run("experiment", f"test-{name}", "fixture", config=b"fixture")
        outputs: list[str] = []
        if name == "s0_certified":
            index = {
                "cases": [
                    {
                        "scale": scale,
                        "seed": seed,
                        "gradient": "R3",
                        "status": "UNKNOWN",
                        "events": {level: {"status": "INIT_UNRESOLVED"} for level in LEVELS},
                    }
                    for scale in ("S", "M", "L")
                    for seed in range(3)
                ]
            }
            path = "certified/index.json"
        elif name in ("s1", "s2"):
            entries = []
            for scale in ("S", "M", "L"):
                for seed in range(3):
                    cell = base_cell(make_donor(scale, seed), 95) if name == "s1" else None
                    for load in (80, 95) if name == "s1" else (60, 80):
                        for tightness in (25,) if name == "s1" else (50, 75):
                            cid = f"{scale.lower()}-{seed}-u{load}" + (
                                f"-t{tightness}" if name == "s2" else ""
                            )
                            outcome_path = f"coverage/outcomes/{cid}.json"
                            outcome = {
                                "initial": {"status": "UNKNOWN"},
                                "events": {
                                    level: {"status": "INIT_UNRESOLVED"} for level in LEVELS
                                },
                            }
                            target = run.write_json(outcome_path, outcome)
                            outputs.append(outcome_path)
                            entry: dict[str, Any] = {
                                "case_id": cid,
                                "outcome": {"path": outcome_path, "sha256": sha256_file(target)},
                            }
                            if name == "s1" and load == 95:
                                assert cell is not None
                                cell_path = f"coverage/cells/{cid}.json"
                                target = run.write_json(cell_path, cell.model_dump(mode="json"))
                                outputs.append(cell_path)
                                entry["cell"] = {"path": cell_path, "sha256": sha256_file(target)}
                            entries.append(entry)
            index = {"cells": entries}
            path = "coverage/index.json"
        else:
            index = {}
            path = "fixture.json"
        run.write_json(path, index)
        outputs.append(path)
        run.finish("completed", outputs=outputs)
        paths[name] = run.dir
        indexes[name] = index
    hashes = {
        key: sha256_file(paths[key] / "manifest.json")
        for key in ("s0_cases", "s0_certified", "s1", "s2")
    }
    return paths, hashes, indexes


def test_c3_rejects_ancestor_changed_between_load_and_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from datetime import datetime, timedelta, timezone

    import yaml
    from experiments.calibration import matrix_build as builder, matrix_build_resume, matrix_records
    from scheduler_core.io.artifacts import Run

    paths, hashes, _ = synthetic_sources(tmp_path)
    source = tmp_path / "sources.yaml"
    source.write_text(yaml.safe_dump({k: str(v) for k, v in paths.items()}))
    monkeypatch.setattr(matrix_records, "_audit_sources", lambda _: hashes)
    config = Path("experiments/configs/calibration/matrix_c3_s_06.yaml")

    class Expired(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> "Expired":
            return cls.fromtimestamp(
                (datetime.now(timezone.utc) + timedelta(days=1)).timestamp(), tz or timezone.utc
            )

    monkeypatch.setattr(builder, "datetime", Expired)
    prior = builder.build(config, source, root=tmp_path)
    assert prior is not None and Run(tmp_path, prior).manifest.status == "partial"
    load = matrix_build_resume._load_resume

    def change(*args: Any) -> matrix_build_resume.ResumeEvidence:
        result = load(*args)
        assert prior is not None
        (prior / "unexpected.json").write_bytes(b"{}")
        return result

    monkeypatch.setattr(matrix_build_resume, "_load_resume", change)
    with pytest.raises(ValueError, match="coverage archive changed"):
        builder.build(config, source, root=tmp_path, resume_run=prior)
    (child,) = [p for p in prior.parent.iterdir() if p.is_dir() and p != prior]
    assert Run(tmp_path, child).manifest.status == "failed"
    assert Run(tmp_path, prior).manifest.status == "partial"
