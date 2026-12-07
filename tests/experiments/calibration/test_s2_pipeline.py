"""Recovery uses only witnesses valid under the tightened instance."""

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

import pytest

from experiments.calibration.s1_bounds import calculate_bounds
from experiments.calibration.s1_records import S1Cell
from experiments.calibration.s2_classify import replay_event
from scheduler_core.axis import TimeAxis
from scheduler_core.models import Assignment, Device, Instance, Plan, Task
from scheduler_core.solve_initial import SolveInitialResult
from scheduler_core.validate import validate


def test_invalid_alternate_is_not_a_recovery_witness() -> None:
    instance = Instance(
        axis=TimeAxis(t0=datetime(2020, 1, 1, tzinfo=timezone.utc), horizon_slots=12),
        devices=[Device(id="d01", type="x", capacity=1)],
        tasks=[
            Task(
                id="t",
                experiment_id="e",
                type="x",
                duration=3,
                deadline=9,
                compatible_devices=["d01"],
            )
        ],
    )
    base = Plan(
        id="actual", assignments={"t": Assignment(task_id="t", device_id="d01", start=3, end=6)}
    )
    reference = Plan(
        id="ref", assignments={"t": Assignment(task_id="t", device_id="d01", start=0, end=3)}
    )
    alternate = Plan(
        id="alt", assignments={"t": Assignment(task_id="t", device_id="d01", start=9, end=12)}
    )
    cell = S1Cell(
        case_id="s-0-u80-t75",
        source_case_id="source",
        scale="S",
        seed=0,
        target=80,
        status="CONSTRUCTED",
        bounds=calculate_bounds(instance, 80, 1),
        instance=instance,
        reference=reference,
        alternate=alternate,
        regions=[{"device_id": "d01", "start": 3, "end": 6}],
    )
    cell.bounds["class_bounds"]["heavy"]["proved"] = False
    result = replay_event(cell, base, "heavy", 100)
    assert result["status"] == "ACCEPTED"
    assert result["witness_route"] == "reference"
    assert result["witness"]["parent_id"] == base.id


@pytest.mark.parametrize("solver_status", ["UNKNOWN", "INFEASIBLE"])
def test_unresolved_and_single_witness_conflict(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, solver_status: str
) -> None:
    from experiments.calibration import s0_certify, s2_build
    from scheduler_core.io.manifest import GitInfo

    monkeypatch.setattr(
        "scheduler_core.io.artifacts.git_info", lambda root: GitInfo(commit="a" * 40, dirty=False)
    )

    root = tmp_path / "artifacts"
    s0, s1 = root / "s0", root / "s1"
    instance = Instance(
        axis=TimeAxis(t0=datetime(2020, 1, 1, tzinfo=timezone.utc), horizon_slots=12),
        devices=[Device(id="d", type="x", capacity=1)],
        tasks=[
            Task(
                id="t",
                experiment_id="e",
                type="x",
                duration=3,
                deadline=6,
                compatible_devices=["d"],
            )
        ],
    )
    reference = Plan(
        id="r", assignments={"t": Assignment(task_id="t", device_id="d", start=0, end=3)}
    )
    alternate = Plan(
        id="a", assignments={"t": Assignment(task_id="t", device_id="d", start=7, end=10)}
    )
    assert validate(instance, reference).passed and not validate(instance, alternate).passed
    cell = S1Cell(
        case_id="s-0-u60-t50",
        source_case_id="s",
        scale="S",
        seed=0,
        target=60,
        status="CONSTRUCTED",
        bounds={},
        instance=instance,
        reference=reference,
        alternate=alternate,
    )
    monkeypatch.setattr(s2_build, "preregistered", lambda: ((60, 50, "S", 0),))
    monkeypatch.setattr(
        s2_build,
        "load_sources",
        lambda *args: (
            {("S", 0): object()},
            {},
            {"hashes": {(60, "S", 0): "a" * 64}, "metadata": {}},
        ),
    )
    monkeypatch.setattr(
        s2_build,
        "make_cell",
        lambda *args: {
            "case_id": cell.case_id,
            "load": 60,
            "tightness": 50,
            "cell": cell.model_dump(mode="json"),
        },
    )

    def solve(*args: Any, **kwargs: Any) -> SolveInitialResult:
        return SolveInitialResult(solver_status, None, None, None, None, 0.1, ())

    monkeypatch.setattr(s0_certify, "solve_initial_detailed", solve)
    config = Path("experiments/configs/calibration/s2_v1.yaml")
    if solver_status == "INFEASIBLE":
        with pytest.raises(ValueError, match="contradicts valid reference"):
            s2_build.build(s0, s1, config, root=root)
        manifest_path = next(root.rglob("manifest.json"))
        assert json.loads(manifest_path.read_text(encoding="utf-8"))["status"] == "failed"
    else:
        run = s2_build.build(s0, s1, config, root=root)
        assert run is not None
        outcome = json.loads(
            (run / f"coverage/outcomes/{cell.case_id}.json").read_text(encoding="utf-8")
        )
        assert outcome["initial"]["status"] == "UNKNOWN"
        assert outcome["initial"]["result"]["status"] == "UNKNOWN"
        assert all(row["status"] == "INIT_UNRESOLVED" for row in outcome["events"].values())
