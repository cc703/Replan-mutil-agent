"""Portable checks of offline S0 evidence validation."""

import hashlib
from pathlib import Path
from typing import Any

import pytest

from experiments.calibration.s0_audit import check_cases, checked_file


def test_literal_hash_catches_valid_json_whitespace(tmp_path: Path) -> None:
    path = tmp_path / "data.json"
    path.write_bytes(b'{"x":1}')
    checksum = hashlib.sha256(path.read_bytes()).hexdigest()
    assert checked_file(tmp_path, "data.json", checksum) == {"x": 1}
    path.write_bytes(b'{ "x":1}')
    with pytest.raises(ValueError, match="hash mismatch"):
        checked_file(tmp_path, "data.json", checksum)


def test_missing_frozen_cases_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="missing preregistered cases"):
        check_cases(tmp_path, {"schema_version": 1, "cases": []})


def test_duplicate_json_keys_are_rejected(tmp_path: Path) -> None:
    path = tmp_path / "data.json"
    path.write_text('{"x":1,"x":2}', encoding="utf-8")
    checksum = hashlib.sha256(path.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="duplicate JSON key"):
        checked_file(tmp_path, "data.json", checksum)


def test_invalid_candidate_keeps_row_but_forgery_fails() -> None:
    from datetime import datetime, timezone

    from experiments.calibration.s0_audit import check_method
    from experiments.contracts import Case, MethodResult
    from experiments.metrics import measure
    from scheduler_core.axis import TimeAxis
    from scheduler_core.models import Assignment, Device, Instance, Plan, ReplanParams, Task

    task = Task(
        id="t", experiment_id="x", type="a", duration=2, deadline=2, compatible_devices=["d"]
    )
    instance = Instance(
        axis=TimeAxis(t0=datetime(2026, 1, 1, tzinfo=timezone.utc), horizon_slots=20),
        devices=[Device(id="d", type="a")],
        tasks=[task],
    )
    case = Case(
        case_id="c",
        experiment="e1",
        scale="s",
        seed=1,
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
    plan = Plan(id="p", assignments={"t": Assignment(task_id="t", device_id="d", start=2, end=4)})
    result = MethodResult(status="ok", plan=plan)
    row = measure(case, "m", result)
    assert row.valid is False
    data = {
        "case": case.model_dump(mode="json"),
        "result": result.model_dump(mode="json"),
        "row": row.model_dump(mode="json"),
    }
    assert check_method(data)[1].valid is False
    data["row"]["valid"] = True
    with pytest.raises(ValueError, match="method row mismatch"):
        check_method(data)


def test_pair_denominator_includes_both_missing() -> None:
    from experiments.calibration.s0_audit import method_pairs

    result = method_pairs([], {"event-a", "event-b"})
    assert result["denominator"] == 2
    assert result["valid_pairs"] == 0
    assert all(item["reason"] == "missing_method" for item in result["comparisons"])


def test_source_relationship_rejects_different_donor() -> None:
    from experiments.calibration.s0_audit import check_source
    from experiments.calibration.s0_config import load_config
    from experiments.calibration.s0_construct import build_s0_case
    from scheduler_core.generate import generate_instance

    config = load_config(Path("experiments/configs/calibration/s0_v1.yaml"))
    record = build_s0_case("S", 0, "R0", config).model_dump(mode="json")
    source = generate_instance("S", 0.6, 0.25, 0).model_dump(mode="json")
    check_source(record, source)
    source["tasks"][0]["duration"] += 1
    with pytest.raises(ValueError, match="source instance mismatch"):
        check_source(record, source)


def test_source_hash_association_rejects_tampering() -> None:
    from experiments.calibration.s0_audit import check_source
    from experiments.calibration.s0_config import load_config
    from experiments.calibration.s0_construct import build_s0_case
    from scheduler_core.generate import generate_instance

    config = load_config(Path("experiments/configs/calibration/s0_v1.yaml"))
    record = build_s0_case("S", 0, "R0", config).model_dump(mode="json")
    record["source_instance_sha256"] = "0" * 64
    source = generate_instance("S", 0.6, 0.25, 0).model_dump(mode="json")
    with pytest.raises(ValueError, match="source instance mismatch"):
        check_source(record, source)


def test_archived_source_link_rejects_association_tampering(tmp_path: Path) -> None:
    import json

    from experiments.calibration.s0_audit import check_source_link
    from experiments.calibration.s0_config import load_config
    from experiments.calibration.s0_construct import build_s0_case
    from scheduler_core.generate import generate_instance

    config = load_config(Path("experiments/configs/calibration/s0_v1.yaml"))
    record = build_s0_case("S", 0, "R0", config).model_dump(mode="json")
    source = generate_instance("S", 0.6, 0.25, 0).model_dump(mode="json")
    path = tmp_path / "source.json"
    path.write_text(json.dumps(source), encoding="utf-8")
    record["provenance"]["source"] = {
        "path": "source.json",
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "semantic_sha256": record["source_instance_sha256"],
    }
    check_source_link(tmp_path, record)
    record["provenance"]["source"]["semantic_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="source link mismatch"):
        check_source_link(tmp_path, record)


def test_reused_baseline_requires_identical_predecessor_bytes(tmp_path: Path) -> None:
    from experiments.calibration.s0_audit import check_reused_baselines, digest
    from scheduler_core.io.artifacts import ArtifactStore
    from scheduler_core.io.manifest import GitInfo

    store = ArtifactStore(tmp_path)
    git = GitInfo(commit="a" * 40, dirty=False)
    build = store.new_run("experiment", "p8-calibration-s0", "build", config="x", git=git)
    build.write_json("cases/index.json", {})
    build.finish("completed", outputs=["cases/index.json"])
    build_link = build.dir.relative_to(store.root).as_posix()
    metadata = {
        "cases_manifest_sha256": digest(build.dir / "manifest.json"),
        "cases_index_sha256": digest(build.dir / "cases/index.json"),
        "budget_started_at": "2026-01-01T00:00:00+00:00",
    }
    old = store.new_run(
        "experiment",
        "p8-calibration-s0-certify",
        "old",
        config="x",
        git=git,
        inputs=[build_link],
        metadata=metadata,
    )
    name = "certified/c-baseline.json"
    old.write_json(name, {"status": "UNKNOWN", "result": {"status": "UNKNOWN"}})
    old.finish("failed", outputs=[name])
    checksum = digest(old.dir / name)
    new = store.new_run(
        "experiment",
        "p8-calibration-s0-certify",
        "new",
        config="x",
        git=git,
        inputs=[build_link, old.dir.relative_to(store.root).as_posix()],
        metadata={**metadata, "reuse_baselines_manifest_sha256": digest(old.dir / "manifest.json")},
    )
    new.write_json(name, {"status": "UNKNOWN", "result": {"status": "UNKNOWN"}})
    index: dict[str, Any] = {
        "cases": [
            {
                "baseline": {
                    "path": name,
                    "sha256": checksum,
                    "reused_from": {"path": name, "sha256": checksum},
                }
            }
        ]
    }
    new.finish("completed", outputs=[name])
    check_reused_baselines(tmp_path, build.dir, new.dir, index)
    index["cases"][0]["baseline"]["reused_from"]["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="hash mismatch"):
        check_reused_baselines(tmp_path, build.dir, new.dir, index)


def test_initial_result_rejects_baseline_tampering(tmp_path: Path) -> None:
    import json
    from experiments.calibration.s0_audit import check_initial_result
    from experiments.contracts import MethodResult
    from scheduler_core.models import Plan

    plan = Plan(id="base", assignments={})
    baseline: dict[str, Any] = {
        "status": "certified",
        "result": {
            "status": "OPTIMAL",
            "plan": plan.model_dump(mode="json"),
            "gap": 0.0,
            "wall_seconds": 1.5,
            "reasons": [],
        },
    }
    first = MethodResult(status="ok", plan=plan, solver_status="OPTIMAL", gap=0.0, elapsed_s=1.5)

    def save(name: str, value: Any) -> dict[str, str]:
        path = tmp_path / name
        path.write_text(json.dumps(value), encoding="utf-8")
        return {"path": name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}

    base_link: dict[str, Any] = {"status": "certified", **save("base.json", baseline)}
    initial_link = save("first.json", first.model_dump(mode="json"))
    check_initial_result(tmp_path, base_link, initial_link)
    baseline["result"]["wall_seconds"] = 2.0
    base_link.update(save("base.json", baseline))
    with pytest.raises(ValueError, match="isolated initial result mismatch"):
        check_initial_result(tmp_path, base_link, initial_link)
    with pytest.raises(ValueError, match="without certified baseline"):
        check_initial_result(tmp_path, {"status": "UNKNOWN"}, initial_link)


def test_reused_baseline_missing_label_rejected(tmp_path: Path) -> None:
    from experiments.calibration.s0_audit import check_reused_baselines, digest
    from scheduler_core.io.artifacts import ArtifactStore
    from scheduler_core.io.manifest import GitInfo

    store = ArtifactStore(tmp_path)
    git = GitInfo(commit="a" * 40, dirty=False)
    build = store.new_run("experiment", "p8-calibration-s0", "build", config="x", git=git)
    build.write_json("cases/index.json", {})
    build.finish("completed", outputs=["cases/index.json"])
    link = build.dir.relative_to(store.root).as_posix()
    meta = {
        "cases_manifest_sha256": digest(build.dir / "manifest.json"),
        "cases_index_sha256": digest(build.dir / "cases/index.json"),
        "budget_started_at": "t",
    }
    old = store.new_run(
        "experiment",
        "p8-calibration-s0-certify",
        "old",
        config="x",
        git=git,
        inputs=[link],
        metadata=meta,
    )
    old.write_json("certified/c-baseline.json", {"result": {"status": "UNKNOWN"}})
    old.finish("failed", outputs=["certified/c-baseline.json"])
    new = store.new_run(
        "experiment",
        "p8-calibration-s0-certify",
        "new",
        config="x",
        git=git,
        inputs=[link, old.dir.relative_to(store.root).as_posix()],
        metadata={**meta, "reuse_baselines_manifest_sha256": digest(old.dir / "manifest.json")},
    )
    new.finish("completed")
    with pytest.raises(ValueError, match="coverage mismatch"):
        check_reused_baselines(tmp_path, build.dir, new.dir, {"cases": [{"baseline": {}}]})


def test_event_and_witness_tampering_rejected() -> None:
    from experiments.calibration.s0_audit import check_event_order
    from experiments.calibration.s0_config import load_config
    from experiments.calibration.s0_construct import build_s0_case
    from experiments.calibration.s0_events import certify_event
    from experiments.contracts import Case
    from scheduler_core.models import ReplanParams

    config = load_config(Path("experiments/configs/calibration/s0_v1.yaml"))
    record = build_s0_case("S", 0, "R0", config)
    assert record.instance and record.reference and record.alternate
    case = Case(
        case_id="c",
        experiment="e2",
        scale="s",
        seed=0,
        repeat=0,
        factor="method",
        factor_value="default",
        severity="heavy",
        slot_minutes=5,
        instance=record.instance,
        base=record.reference,
        events=[],
        context=None,
        params=ReplanParams(),
    )
    output = certify_event(
        case, record.regions, [record.reference, record.alternate], "heavy", 50000
    )
    data = {
        k: v.model_dump(mode="json") if hasattr(v, "model_dump") else v
        for k, v in output.items()
        if k != "case"
    }
    source = record.model_dump(mode="json")
    check_event_order(case, source, "heavy", data)
    for field in ("event", "witness"):
        altered = dict(data)
        altered[field] = {}
        with pytest.raises(ValueError, match="first event mismatch"):
            check_event_order(case, source, "heavy", altered)


def test_pair_collection_rejects_unexpected_or_duplicate_rows() -> None:
    from experiments.calibration.s0_audit import method_pairs
    from experiments.contracts import ResultRow

    row = ResultRow(
        case_id="c",
        experiment="e2",
        scale="s",
        seed=0,
        repeat=0,
        factor="method",
        factor_value="default",
        severity="heavy",
        slot_minutes=5,
        method="b2",
        source="offline",
        status="ok",
        input_sha256="a",
        event_sha256="b",
        generated=True,
        valid=True,
    )
    with pytest.raises(ValueError, match="unexpected pair case"):
        method_pairs([row], set())
    with pytest.raises(ValueError, match="duplicate method row"):
        method_pairs([row, row], {"c"})
    other = row.model_copy(update={"method": "m", "event_sha256": "different"})
    with pytest.raises(ValueError, match="pair input or event mismatch"):
        method_pairs([row, other], {"c"})
