"""Constructive catalog integration and integrity checks."""

import json
from unittest.mock import patch
from scheduler_core.io.manifest import GitInfo
from pathlib import Path

import pytest
from scheduler_core.io import ArtifactStore
from experiments.baseline_audit import audit
from experiments.baseline_store import load_baseline
from experiments.config import load_config
from experiments.slots import convert_baseline_plan


def test_catalog_roundtrip_and_tampering(tmp_path: Path) -> None:
    source = Path("experiments/configs/experiments/smoke-feasible.yaml").read_bytes()
    config = load_config(Path("experiments/configs/experiments/smoke-feasible.yaml"))
    config = config.model_copy(
        update={"scales": ["s"], "utilizations": [0.6], "deadline_tightness": [0.25]}
    )
    with patch(
        "scheduler_core.io.artifacts.git_info", return_value=GitInfo(commit="a" * 40, dirty=False)
    ):
        run = audit(config, source, ArtifactStore(tmp_path), "test")
    args = (run.dir, "s", 0.6, 0.25, 0, config.baseline, config.objective_weight_decimals)
    result, bundles = load_baseline(*args, config.event_search_limit)
    assert result.instance is not None and result.base is not None
    assert set(bundles) == {"light", "medium", "heavy"}
    assert convert_baseline_plan(convert_baseline_plan(result.base, 5, 10), 10, 5) == result.base
    with pytest.raises(KeyError):
        load_baseline(*args, config.event_search_limit + 1)
    index_path = run.dir / "catalog.json"
    original_index = index_path.read_bytes()
    index_path.chmod(0o666)
    index_path.write_bytes(b"{}")
    with pytest.raises(ValueError, match="index hash mismatch"):
        load_baseline(*args, config.event_search_limit)
    index_path.write_bytes(original_index)
    index = json.loads((run.dir / "catalog.json").read_text())
    path = run.dir / next(iter(index.values()))["path"]
    path.chmod(0o666)
    path.write_text("{}")
    with pytest.raises(ValueError, match="hash mismatch"):
        load_baseline(*args, config.event_search_limit)


def test_identity_tamper_and_legacy_read(tmp_path: Path) -> None:
    import hashlib
    from simulator.log import content_hash

    config_path = Path("experiments/configs/experiments/smoke-feasible.yaml")
    config = load_config(config_path).model_copy(
        update={"scales": ["s"], "utilizations": [0.6], "deadline_tightness": [0.25], "seeds": [0]}
    )
    with patch(
        "scheduler_core.io.artifacts.git_info", return_value=GitInfo(commit="a" * 40, dirty=False)
    ):
        run = audit(config, config_path.read_bytes(), ArtifactStore(tmp_path), "test")
    args = (
        run.dir,
        "s",
        0.6,
        0.25,
        0,
        config.baseline,
        config.objective_weight_decimals,
        config.event_search_limit,
    )
    index_path = run.dir / "catalog.json"
    index = json.loads(index_path.read_text())
    entry = next(iter(index.values()))
    cell = run.dir / entry["path"]
    original = json.loads(cell.read_text())

    def save(payload: dict[str, object]) -> None:
        cell.chmod(0o666)
        cell.write_text(json.dumps(payload), encoding="utf-8")
        entry["sha256"] = hashlib.sha256(cell.read_bytes()).hexdigest()
        index_path.chmod(0o666)
        index_path.write_text(json.dumps(index), encoding="utf-8")
        sidecar = run.dir / "catalog.sha256"
        sidecar.chmod(0o666)
        sidecar.write_text(hashlib.sha256(index_path.read_bytes()).hexdigest(), encoding="ascii")

    changed = json.loads(json.dumps(original))
    changed["baseline"]["base"]["id"] = "constructive_v1.plan_v2." + "0" * 64
    save(changed)
    with pytest.raises(ValueError, match="identity mismatch"):
        load_baseline(*args)
    changed = json.loads(json.dumps(original))
    del changed["baseline"]["metadata"]["plan_identity_version"]
    save(changed)
    with pytest.raises(ValueError, match="missing identity"):
        load_baseline(*args)
    changed = json.loads(json.dumps(original))
    changed["baseline"]["metadata"].pop("identity_inputs")
    save(changed)
    with pytest.raises(ValueError, match="identity mismatch"):
        load_baseline(*args)
    changed = json.loads(json.dumps(original))
    changed["baseline"]["metadata"]["plan_identity_version"] = None
    save(changed)
    with pytest.raises(ValueError, match="unsupported"):
        load_baseline(*args)
    changed = json.loads(json.dumps(original))
    metadata = changed["baseline"]["metadata"]
    metadata.pop("plan_identity_version")
    metadata.pop("identity_inputs")
    changed["baseline"]["base"]["id"] = content_hash(
        {
            "scale": "S",
            "utilization": 0.6,
            "tightness": 0.25,
            "seed": 0,
            "attempt": metadata["attempt"],
        }
    )
    save(changed)
    legacy, _ = load_baseline(*args)
    assert legacy.base and not legacy.base.id.startswith("constructive_v1.plan_v2.")
    assert "plan_identity_version" not in legacy.metadata
