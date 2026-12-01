from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from experiments.calibration import s0_certify
from scheduler_core.axis import TimeAxis
from scheduler_core.models import Device, Instance, Plan, Assignment, Task
from scheduler_core.solve_initial import SolveInitialResult


def sample() -> tuple[Instance, Plan]:
    instance = Instance(
        axis=TimeAxis(t0=datetime(2020, 1, 1, tzinfo=timezone.utc), horizon_slots=10),
        devices=[Device(id="d", type="x", capacity=1)],
        tasks=[Task(id="t", experiment_id="e", type="x", duration=2, compatible_devices=["d"])],
    )
    return instance, Plan(
        id="p", assignments={"t": Assignment(task_id="t", device_id="d", start=1, end=3)}
    )


def test_budget_does_not_call_solver(monkeypatch: pytest.MonkeyPatch) -> None:
    instance, plan = sample()

    def fail(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("solver called")

    monkeypatch.setattr(s0_certify, "solve_initial_detailed", fail)
    result = s0_certify.certify_baseline(instance, [plan, plan], 0, datetime.now(timezone.utc))
    assert result["status"] == "BUDGET_EXHAUSTED"


def test_infeasible_conflict_is_retained(monkeypatch: pytest.MonkeyPatch) -> None:
    instance, plan = sample()
    calls: list[dict[str, Any]] = []

    def solve(inst: Instance, **kwargs: Any) -> SolveInitialResult:
        calls.append(kwargs)
        return SolveInitialResult("INFEASIBLE", None, None, None, None, 0.1, ())

    monkeypatch.setattr(s0_certify, "solve_initial_detailed", solve)
    result = s0_certify.certify_baseline(
        instance, [plan, plan], 2, datetime.now(timezone.utc) + timedelta(minutes=1)
    )
    assert result["status"] == "INFEASIBLE_WITNESS_CONFLICT"
    assert calls == [{"time_limit_s": 10, "num_workers": 8, "seed": 2}]


@pytest.mark.parametrize(
    "mode", ["unresolved", "accepted", "budget", "source_partial", "write_failure", "reuse"]
)
def test_cli_retains_all_cells_without_solver(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    from pathlib import Path
    import hashlib
    import json
    from experiments.calibration.s0_config import case_id, parse_config, preregistered
    from experiments.calibration.s0_schema import S0CaseRecord
    from scheduler_core.io.artifacts import ArtifactStore
    from scheduler_core.io.manifest import GitInfo
    from scheduler_core.io.artifacts import Run

    accepted = mode in {"accepted", "budget", "reuse"}
    from simulator.log import content_hash

    monkeypatch.setattr(
        "scheduler_core.io.artifacts.git_info", lambda root: GitInfo(commit="a" * 40, dirty=False)
    )

    root = tmp_path / "artifacts"
    raw = Path("experiments/configs/calibration/s0_v1.yaml").read_bytes()
    config = parse_config(raw)
    store = ArtifactStore(root)
    run = store.new_run("experiment", "p8-calibration-s0", "build", config=raw, seeds=config.seeds)
    links = []
    outputs = []
    for gradient, scale, seed in preregistered(config):
        name = case_id(scale, seed, gradient)
        record = S0CaseRecord(
            case_id=name,
            family="controlled_overlay_v1",
            gradient=gradient,
            scale=scale,
            seed=seed,
            status="UNRESOLVED",
            reason="fixture",
            source_instance_sha256="a" * 64,
        )
        if accepted and (gradient, scale, seed) == ("R3", "S", 0):
            instance, plan = sample()
            record.status = "ACCEPTED"
            record.instance = instance
            record.instance_sha256 = content_hash(instance)
            record.reference = plan
            record.alternate = plan
            record.regions = [{"device_id": "d", "start": 0, "end": 5}]
        path = f"cases/{name}.json"
        written = run.write_json(path, record.model_dump(mode="json"))
        outputs.append(path)
        links.append(
            {
                "case_id": name,
                "status": record.status,
                "path": path,
                "sha256": hashlib.sha256(written.read_bytes()).hexdigest(),
            }
        )
    run.write_json("cases/index.json", {"schema_version": 1, "cases": links, "diagnostics": []})
    outputs.append("cases/index.json")
    run.finish("partial" if mode == "source_partial" else "completed", outputs=outputs)

    def fail(*args: Any, **kwargs: Any) -> Any:
        if not accepted:
            raise AssertionError("solver called")
        return SolveInitialResult("FEASIBLE", sample()[1], 0, 0, 0, 0.1, ())

    monkeypatch.setattr(s0_certify, "solve_initial_detailed", fail)
    previous = None
    if mode == "reuse":
        from scheduler_core.validate import validate

        instance, plan = sample()

        def digest(path: Path) -> str:
            return hashlib.sha256(path.read_bytes()).hexdigest()

        previous_run = store.new_run(
            "experiment",
            "p8-calibration-s0-certify",
            "old",
            config=raw,
            seeds=config.seeds,
            inputs=[run.dir.relative_to(root).as_posix()],
            metadata={
                "cases_manifest_sha256": digest(run.dir / "manifest.json"),
                "cases_index_sha256": digest(run.dir / "cases/index.json"),
                "budget_started_at": run.manifest.started_at.isoformat(),
            },
        )
        name = f"certified/{case_id('S', 0, 'R3')}-baseline.json"
        previous_run.write_json(
            name,
            {
                "status": "certified",
                "result": {
                    "status": "FEASIBLE",
                    "plan": plan.model_dump(mode="json"),
                    "gap": 0,
                    "wall_seconds": 0.1,
                    "reasons": [],
                },
                "validation": validate(instance, plan).model_dump(mode="json"),
            },
        )
        previous_run.finish("failed", outputs=[name])
        previous = previous_run.dir

        def forbidden(*args: Any, **kwargs: Any) -> Any:
            raise AssertionError("reused solver called")

        monkeypatch.setattr(s0_certify, "solve_initial_detailed", forbidden)
    if mode == "budget":
        monkeypatch.setattr(
            s0_certify,
            "certify_baseline",
            lambda *a, **kw: {"status": "BUDGET_EXHAUSTED", "result": None, "validation": None},
        )
    if mode == "write_failure":
        original = Run.write_json

        def fail_index(self: Run, rel: str, obj: object) -> Path:
            if rel == "method_inputs/provenance.json":
                raise ValueError("injected failure")
            return original(self, rel, obj)

        monkeypatch.setattr(Run, "write_json", fail_index)
        with pytest.raises(ValueError, match="injected failure"):
            s0_certify.certify(run.dir, root)
        directory = next((root / "runs/experiment/p8-calibration-s0-certify").iterdir())
        manifest = Run(root, directory).manifest
        assert manifest.status == "failed"
        assert "method_inputs/index.json" in manifest.outputs
        assert "certified/failure.json" in manifest.outputs
        return
    result = s0_certify.certify(run.dir, root, reuse_baselines_run=previous)
    index = json.loads((result / "certified/index.json").read_bytes())
    methods = json.loads((result / "method_inputs/index.json").read_bytes())
    assert len(index["cases"]) == 36
    assert len(methods["cases"]) == 9
    assert sum(item["initial_input"] is not None for item in methods["cases"]) == int(
        mode in {"accepted", "reuse"}
    )
    assert Run(root, result).manifest.status == (
        "partial" if mode in {"budget", "source_partial"} else "completed"
    )
