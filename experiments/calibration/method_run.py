"""Run offline methods against a frozen calibration input export."""

import argparse
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from experiments.calibration.method_inputs import check_config
from experiments.contracts import Case, MethodResult
from experiments.methods import execute_method
from experiments.metrics import measure
from experiments.run import _csv
from scheduler_core.io.artifacts import ArtifactStore, Run
from scheduler_core.io.paths import inside, relative_path
from scheduler_core.validate import validate


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read(run: Run, link: dict[str, str]) -> bytes:
    name = link["path"]
    path = run.dir / relative_path(name)
    inside(run.dir, path)
    if name not in run.manifest.outputs:
        raise ValueError(f"unregistered input: {name}")
    data = path.read_bytes()
    if _sha(data) != link["sha256"]:
        raise ValueError(f"input hash mismatch: {name}")
    return data


def jobs_for(run: Run) -> tuple[dict[str, Any], list[tuple[str, Case, str, MethodResult | None]]]:
    """Verify registered inputs and build the deterministic job list."""
    manifest = run.manifest
    if manifest.name != "p8-calibration-method-inputs" or manifest.status != "completed":
        raise ValueError("expected completed calibration export")
    raw = (run.dir / "config.yaml").read_bytes()
    check_config(raw)
    if _sha(raw) != manifest.config_sha256 or "inputs/index.json" not in manifest.outputs:
        raise ValueError("configuration or index not registered")
    index = json.loads((run.dir / "inputs/index.json").read_bytes())
    cells = index["cells"]
    if index["schema_version"] != 1 or len(cells) != 54 or len({c["case_id"] for c in cells}) != 54:
        raise ValueError("invalid cell registry")
    expected = {
        (scale, seed, load, tightness)
        for scale in ("s", "m", "l")
        for seed in range(3)
        for load, tightness in ((80, 25), (95, 25), (60, 50), (80, 50), (60, 75), (80, 75))
    }
    coordinates = set()
    for cell in cells:
        pieces = cell["case_id"].split("-")
        scale, seed = pieces[0], int(pieces[1])
        load, tightness = cell["load"], cell["tightness"]
        expected_id = f"{scale}-{seed}-u{load}" + (f"-t{tightness}" if tightness != 25 else "")
        if cell["case_id"] != expected_id:
            raise ValueError("cell identity disagrees with condition")
        coordinates.add((scale, seed, load, tightness))
    if coordinates != expected:
        raise ValueError("incomplete preregistered coordinates")
    jobs: list[tuple[str, Case, str, MethodResult | None]] = []
    for cell in cells:
        if set(cell["events"]) != {"light", "medium", "heavy"}:
            raise ValueError("invalid event registry")
        initial = cell["initial"]
        if initial is None:
            if any(e["input"] is not None for e in cell["events"].values()):
                raise ValueError("event without initial")
            continue
        payload = json.loads(_read(run, initial))
        case = Case.model_validate(payload["case"])
        first = payload["first_result"]
        original = None
        if first is not None:
            original = MethodResult(
                status="ok" if first["plan"] else "no_plan",
                plan=first["plan"],
                solver_status=first["status"],
                gap=first["gap"],
                elapsed_s=first["wall_seconds"],
                reason="; ".join(first["reasons"]) or None,
                extras={"reused_original_result": True},
            )
        if case.case_id != cell["case_id"] or case.experiment != "e1":
            raise ValueError("initial identity mismatch")
        if (
            set(case.metadata)
            != {"utilization", "deadline_tightness", "source_case_id", "source_instance_sha256"}
            or case.metadata["source_case_id"] != cell["case_id"]
            or case.metadata["utilization"] != cell["load"] / 100
            or case.metadata["deadline_tightness"] != cell["tightness"] / 100
            or case.params.total_budget_s != 10
            or case.params.num_workers != 8
        ):
            raise ValueError("unexpected initial metadata or parameters")
        if original is not None:
            jobs.append((cell["case_id"], case, "cp_sat", original))
        jobs.append((cell["case_id"], case, "edd", None))
        for severity, item in cell["events"].items():
            if (item["input"] is not None) != (item["status"] == "ACCEPTED"):
                raise ValueError("event eligibility mismatch")
            if item["input"] is None:
                continue
            event = Case.model_validate_json(_read(run, item["input"]))
            if (
                original is None
                or event.case_id != f"{cell['case_id']}-{severity}"
                or event.base != original.plan
                or event.metadata != case.metadata
                or event.params != case.params
                or event.severity != severity
                or event.experiment != "e2"
            ):
                raise ValueError("event identity or base mismatch")
            jobs.extend((cell["case_id"], event, method, None) for method in ("b2", "b3", "m"))
    return index, jobs


def run_methods(store: ArtifactStore, inputs_path: Path) -> Path:
    """Archive each attempted job and preserve pending jobs on timeout."""
    source = Run(store.root, inputs_path)
    index, jobs = jobs_for(source)
    raw = (source.dir / "config.yaml").read_bytes()
    run = store.new_run(
        "experiment",
        "p8-calibration-methods",
        "methods",
        config=raw,
        seeds=[0, 1, 2],
        inputs=[source.dir.relative_to(store.root).as_posix()],
        metadata={
            "input_index_sha256": _sha((source.dir / "inputs/index.json").read_bytes()),
            "input_manifest_sha256": _sha((source.dir / "manifest.json").read_bytes()),
        },
    )
    # execute_method currently ignores ExperimentConfig; construct the approved smoke config.
    from experiments.config import ExperimentConfig
    from scheduler_core.models import ReplanParams

    config = ExperimentConfig(
        name="p8_calibration_methods",
        mode="smoke",
        experiments=["e1", "e2"],
        scales=["s", "m", "l"],
        utilizations=[0.6, 0.8, 0.95],
        deadline_tightness=[0.25, 0.5, 0.75],
        severities=["light", "medium", "heavy"],
        seeds=[0, 1, 2],
        repeats=1,
        methods={"e1": ["cp_sat", "edd"], "e2": ["b2", "b3", "m"]},
        solver=ReplanParams(total_budget_s=10, num_workers=8),
    )
    deadline = datetime.now(timezone.utc) + timedelta(minutes=180)
    rows, records, outputs, pending = [], [], [], []
    try:
        run.write_json("methods/coverage.json", index)
        outputs.append("methods/coverage.json")
        for source_id, case, method, first in jobs:
            if first is None and datetime.now(timezone.utc) + timedelta(seconds=10) > deadline:
                pending.append(
                    {"source_case_id": source_id, "case_id": case.case_id, "method": method}
                )
                continue
            try:
                result = first if first is not None else execute_method(case, method, config)
            except Exception as error:
                result = MethodResult(
                    status="error", plan=None, reason=f"{type(error).__name__}: {error}"
                )
            result = result.model_copy(
                update={"extras": {**result.extras, "case_metadata": case.metadata}}
            )
            row = measure(case, method, result)
            validation = (
                validate(
                    case.instance, result.plan, base=case.base, context=case.context
                ).model_dump(mode="json")
                if result.plan
                else None
            )
            name = f"methods/rows/{case.case_id}-{method}.json"
            file = run.write_json(
                name,
                {
                    "case": case.model_dump(mode="json"),
                    "result": result.model_dump(mode="json"),
                    "row": row.model_dump(mode="json"),
                    "validation": validation,
                },
            )
            outputs.append(name)
            records.append(
                {
                    "source_case_id": source_id,
                    "case_id": case.case_id,
                    "method": method,
                    "path": name,
                    "sha256": _sha(file.read_bytes()),
                    "input_sha256": row.input_sha256,
                    "event_sha256": row.event_sha256,
                }
            )
            rows.append(row)
        run.write_json(
            "methods/index.json", {"schema_version": 1, "rows": records, "pending": pending}
        )
        outputs.append("methods/index.json")
        outputs.append(_csv(run, rows))
        from experiments.calibration.method_report import render

        outputs.extend(render(rows, run, config, index, pending))
        run.finish("partial" if pending else "completed", outputs=outputs)
    except BaseException:
        run.finish("failed", outputs=outputs)
        raise
    return run.dir


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs-run", type=Path, required=True)
    args = parser.parse_args()
    print(run_methods(ArtifactStore(), args.inputs_run))


if __name__ == "__main__":
    main()
