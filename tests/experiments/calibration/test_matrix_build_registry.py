from typing import Any
from pathlib import Path

from collections import Counter
import pytest
from experiments.calibration.matrix_registry import registry, select
from experiments.calibration.matrix_config import parse_config


def test_registry_complete_and_disjoint() -> None:
    rows = registry()
    assert len(rows) == len({r["case_id"] for r in rows}) == 810
    assert sum(len(r["events"]) for r in rows) == 2430
    assert Counter(r["batch"] for r in rows) == {
        "RECONSTRUCTED": 63,
        "C0": 18,
        "C1": 27,
        "C2": 54,
        "C3": 648,
    }
    shards = [
        r["case_id"] for s in ("S", "M", "L") for n in range(6, 30, 3) for r in select("C3", s, n)
    ]
    assert len(shards) == len(set(shards)) == 648


def test_invalid_shard_and_config() -> None:
    with pytest.raises(ValueError):
        select("C3", "S", 7)
    with pytest.raises(ValueError):
        parse_config(b"batch: C0\n")


def test_old_s0_and_95_proof_are_reproduced() -> None:
    from pathlib import Path
    from experiments.calibration.matrix_cells import make_donor, base_cell, derive
    from experiments.calibration.s0_config import load_config
    from experiments.calibration.s0_construct import build_s0_case
    from experiments.calibration.s1_cells import build_cell
    from experiments.calibration.s1_config import load_config as load_s1

    donor = make_donor("S", 0)
    old = build_s0_case(
        "S", 0, "R3", load_config(Path("experiments/configs/calibration/s0_v1.yaml"))
    )
    assert donor == old
    cell = base_cell(donor, 95)
    assert cell == build_cell(
        donor, 95, load_s1(Path("experiments/configs/calibration/s1_v1.yaml"))
    )
    assert cell is not None
    derived = derive(cell, 50)
    assert derived["status"] == "INIT_PROVEN_INFEASIBLE"
    assert derived["source_cell"]["bounds"]["initial_infeasible"]
    assert "cell" not in derived


def test_deadline_transform_preserves_reference_and_resources() -> None:
    from experiments.calibration.matrix_cells import make_donor, base_cell, derive

    donor = make_donor("S", 0)
    cell = base_cell(donor, 60)
    assert cell is not None and cell.instance is not None
    result = derive(cell, 75)
    assert result["reference_validation"]["passed"]
    assert result["cell"]["instance"]["blocked"] == cell.instance.model_dump(mode="json")["blocked"]
    assert result["cell"]["instance"]["axis"] == cell.instance.model_dump(mode="json")["axis"]
    assert len(result["deadline_records"]) == len(cell.instance.tasks)


@pytest.mark.parametrize(
    "solver_status,manifest_status", [("UNKNOWN", "completed"), ("BUDGET_EXHAUSTED", "partial")]
)
def test_c0_keeps_all_cells_and_distinguishes_unknown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, solver_status: str, manifest_status: str
) -> None:
    import json
    from pathlib import Path
    import experiments.calibration.matrix_build as builder

    paths, hashes, _ = synthetic_sources(tmp_path)
    monkeypatch.setattr(builder, "load_sources", lambda _: (paths, hashes))
    monkeypatch.setattr(
        builder,
        "certify_baseline",
        lambda *args: {"status": solver_status, "result": None, "validation": None},
    )
    run = builder.build(
        Path("experiments/configs/calibration/matrix_c0.yaml"),
        Path("experiments/configs/calibration/matrix_sources.yaml"),
        root=tmp_path,
    )
    assert run is not None
    registry = json.loads((run / "coverage/registry.json").read_text(encoding="utf-8"))
    index = json.loads((run / "coverage/index.json").read_text(encoding="utf-8"))
    assert len(registry["cells"]) == 810 and len(index["cells"]) == 18
    statuses = set()
    for link in index["cells"]:
        outcome = json.loads((run / link["outcome"]["path"]).read_text(encoding="utf-8"))
        statuses.add(outcome["initial"]["status"])
        if outcome["initial"]["status"] == "INIT_PROVEN_INFEASIBLE":
            assert outcome["events"]["heavy"]["status"] == "NOT_APPLICABLE_INIT_PROVEN_INFEASIBLE"
    assert statuses == {solver_status, "INIT_PROVEN_INFEASIBLE"}
    assert (
        json.loads((run / "manifest.json").read_text(encoding="utf-8"))["status"] == manifest_status
    )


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
