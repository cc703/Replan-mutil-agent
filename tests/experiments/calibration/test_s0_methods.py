import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from experiments.calibration import s0_methods
from experiments.calibration.s0_config import case_id, parse_config, preregistered
from experiments.cases import _post
from experiments.config import ExperimentConfig
from experiments.contracts import Case, MethodResult
from scheduler_core.axis import TimeAxis
from scheduler_core.io.artifacts import ArtifactStore, Run
from scheduler_core.io.manifest import GitInfo
from scheduler_core.models import (
    Assignment,
    Device,
    DeviceOutage,
    Instance,
    Plan,
    ReplanParams,
    Task,
)
from simulator.log import content_hash

CONFIG = Path(__file__).resolve().parents[3] / "experiments/configs/calibration/s0_v1.yaml"
WITNESS = "certified/witness.json"
MARKER = "S0-PRIVATE-CONSTRUCTION-WITNESS"


def certified_fixture(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    expired: bool = False,
    wrong_directory: bool = False,
    wrong_index_hash: bool = False,
) -> tuple[ArtifactStore, Path]:
    git = GitInfo(commit="a" * 40, dirty=False)
    monkeypatch.setattr("scheduler_core.io.artifacts.git_info", lambda _root: git)
    raw = CONFIG.read_bytes()
    config = parse_config(raw)
    store = ArtifactStore(tmp_path / "artifacts")
    now = datetime.now(timezone.utc)
    started = now - (timedelta(hours=2) if expired else timedelta(seconds=1))
    run = store.new_run(
        "experiment",
        s0_methods.CERTIFIED_RUN,
        "test",
        config=raw,
        metadata={"budget_started_at": started.isoformat()},
    )
    outputs = []

    def write(name: str, obj: object) -> dict[str, str]:
        path = run.write_json(name, obj)
        outputs.append(name)
        return {"path": name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}

    source = case_id("S", 0, "R3")
    instance = Instance(
        axis=TimeAxis(t0=now, horizon_slots=8),
        devices=[Device(id="d01", type="t")],
        tasks=[Task(id="a", experiment_id="e", type="t", duration=1, compatible_devices=["d01"])],
    )
    initial = Case(
        case_id=source,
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
        params=ReplanParams(total_budget_s=10, num_workers=8),
        metadata={"source_case_id": source, "source_instance_sha256": content_hash(instance)},
    )
    plan = Plan(
        id="first-cp-sat",
        assignments={"a": Assignment(task_id="a", device_id="d01", start=1, end=2)},
    )
    event = DeviceOutage(device_id="d01", start=1, end=2)
    post = _post(
        initial.model_copy(
            update={
                "case_id": source + "-light",
                "experiment": "e2",
                "severity": "light",
                "base": plan,
            }
        ),
        event,
    )
    first = MethodResult(status="ok", plan=plan, solver_status="FEASIBLE", elapsed_s=0.125)
    index = []
    for grade, scale, seed in preregistered(config):
        if grade != "R3":
            continue
        key = case_id(scale, seed, grade)
        events = dict.fromkeys(s0_methods.SEVERITIES)
        initial_link = result_link = None
        if key == source:
            initial_name = (
                "certified/initial.json" if wrong_directory else "method_inputs/initial.json"
            )
            initial_link = write(initial_name, initial.model_dump(mode="json"))
            result_link = write("method_inputs/result.json", first.model_dump(mode="json"))
            events = {
                **events,
                "light": write("method_inputs/light.json", post.model_dump(mode="json")),
            }
        index.append(
            {
                "case_id": key,
                "initial_input": initial_link,
                "initial_result": result_link,
                "events": events,
            }
        )
    write(WITNESS, {"marker": MARKER})
    link = write(s0_methods.INPUT_INDEX, {"schema_version": 1, "cases": index})
    write(
        s0_methods.INPUT_PROVENANCE,
        {"index_sha256": "0" * 64 if wrong_index_hash else link["sha256"]},
    )
    run.finish("completed", outputs=outputs)
    return store, run.dir


def test_run_uses_first_solve_and_preserves_failed_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store, certified = certified_fixture(tmp_path, monkeypatch)
    calls = []

    def execute(case: Case, method: str, config: ExperimentConfig) -> MethodResult:
        calls.append(method)
        assert config.online_enabled is False
        plan = Plan(
            id="after",
            parent_id=case.base.id if case.base else None,
            assignments={"a": Assignment(task_id="a", device_id="d01", start=2, end=3)},
        )
        if method == "b3":
            raise RuntimeError("local adapter failed")
        return MethodResult(status="ok", plan=plan)

    monkeypatch.setattr(s0_methods, "execute_method", execute)
    run = s0_methods.run_methods(store, certified)
    data = json.loads((run / "methods/index.json").read_bytes())
    assert calls == ["edd", "b2", "b3", "m"]
    assert [row["method"] for row in data["rows"]] == ["cp_sat", *calls]
    results = [json.loads((run / row["path"]).read_bytes()) for row in data["rows"]]
    assert results[0]["result"]["elapsed_s"] == 0.125
    assert results[0]["row"]["valid"] is True
    assert results[3]["result"]["status"] == "error"
    assert results[2]["row"]["input_sha256"] == results[4]["row"]["input_sha256"]
    assert results[2]["row"]["event_sha256"] == results[4]["row"]["event_sha256"]


def test_expired_run_records_skips_with_prior_baseline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store, certified = certified_fixture(tmp_path, monkeypatch, expired=True)

    def forbidden(*_args: object) -> object:
        raise AssertionError("method invoked after the shared budget")

    monkeypatch.setattr(s0_methods, "execute_method", forbidden)
    path = s0_methods.run_methods(store, certified)
    manifest = Run(store.root, path).manifest
    index = json.loads((path / "methods/index.json").read_bytes())
    assert manifest.status == "partial"
    assert [row["status"] for row in index["rows"]] == [
        "ok",
        "skipped",
        "skipped",
        "skipped",
        "skipped",
    ]


@pytest.mark.parametrize("wrong_directory", [True, False])
def test_methods_reject_unregistered_or_tampered_input(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, wrong_directory: bool
) -> None:
    store, certified = certified_fixture(
        tmp_path,
        monkeypatch,
        wrong_directory=wrong_directory,
        wrong_index_hash=not wrong_directory,
    )
    reason = "unregistered method input" if wrong_directory else "method input hash mismatch"
    with pytest.raises(ValueError, match=reason):
        s0_methods.run_methods(store, certified)
