"""Run the existing offline methods using only certified, witness-free Case inputs."""

import argparse
import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

from pydantic import Field

from experiments.calibration.s0_config import S0Config, case_id, parse_config, preregistered
from experiments.config import ExperimentConfig
from experiments.contracts import Case, MethodResult, Model
from experiments.methods import execute_method
from experiments.metrics import measure
from scheduler_core.io.artifacts import ArtifactStore, Run
from scheduler_core.io.paths import inside, relative_path
from scheduler_core.models import DeviceOutage, ReplanParams
from simulator.log import content_hash

Severity = Literal["light", "medium", "heavy"]
SEVERITIES: tuple[Severity, ...] = ("light", "medium", "heavy")
CERTIFIED_RUN = "p8-calibration-s0-certify"
METHODS_RUN = "p8-calibration-s0-methods"
INPUT_INDEX = "method_inputs/index.json"
INPUT_PROVENANCE = "method_inputs/provenance.json"


class FileLink(Model):
    path: str
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class MethodInput(Model):
    case_id: str
    initial_input: FileLink | None
    initial_result: FileLink | None
    events: dict[Severity, FileLink | None]


class MethodInputs(Model):
    schema_version: Literal[1]
    cases: list[MethodInput]


class InputProvenance(Model):
    index_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class MethodJob:
    source_case_id: str
    case: Case
    method: str
    first_result: MethodResult | None = None


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_registered(certified: Path, name: str, outputs: set[str]) -> bytes:
    file = relative_path(name)
    if not file.is_relative_to("method_inputs") or name not in outputs:
        raise ValueError(f"unregistered method input {name}")
    target = certified / file
    inside(certified, target)
    return target.read_bytes()


def _read_input(certified: Path, link: FileLink, outputs: set[str]) -> bytes:
    data = _read_registered(certified, link.path, outputs)
    if _sha(data) != link.sha256:
        raise ValueError(f"method input hash mismatch: {link.path}")
    return data


def _case_for(
    certified: Path,
    outputs: set[str],
    link: FileLink,
    scale: str,
    seed: int,
    severity: str,
    config: S0Config,
) -> Case:
    case = Case.model_validate_json(_read_input(certified, link, outputs))
    source = case_id(scale, seed, "R3")
    source_sha = case.metadata.get("source_instance_sha256")
    initial = severity == "none"
    if (
        set(case.metadata) != {"source_case_id", "source_instance_sha256"}
        or case.metadata["source_case_id"] != source
        or not isinstance(source_sha, str)
        or len(source_sha) != 64
        or any(digit not in "0123456789abcdef" for digit in source_sha)
        or case.case_id != (source if initial else f"{source}-{severity}")
        or case.experiment != ("e1" if initial else "e2")
        or case.scale != scale.lower()
        or case.seed != seed
        or case.repeat != 0
        or case.factor != "method"
        or case.factor_value != "default"
        or case.severity != severity
        or case.failure is not None
        or case.slot_minutes != case.instance.axis.slot_minutes
        or case.params
        != ReplanParams(
            seed=seed, total_budget_s=float(config.solver_seconds), num_workers=config.workers
        )
    ):
        raise ValueError(f"unexpected method Case: {case.case_id}")
    if initial:
        if case.base is not None or case.context is not None or case.events:
            raise ValueError(f"E1 input contains replan data: {case.case_id}")
        if source_sha != content_hash(case.instance):
            raise ValueError(f"E1 input instance hash mismatch: {case.case_id}")
    elif (
        case.base is None
        or case.context is None
        or len(case.events) != 1
        or not isinstance(case.events[0], DeviceOutage)
    ):
        raise ValueError(f"E2 input needs exactly one certified outage: {case.case_id}")
    return case


def _work_for(
    directory: Path,
    outputs: set[str],
    inputs: MethodInput,
    scale: str,
    seed: int,
    config: S0Config,
) -> list[MethodJob]:
    if set(inputs.events) != set(SEVERITIES):
        raise ValueError(f"missing severities: {inputs.case_id}")
    if inputs.initial_input is None or inputs.initial_result is None:
        if (
            inputs.initial_input is not None
            or inputs.initial_result is not None
            or any(inputs.events.values())
        ):
            raise ValueError(f"incomplete initial evidence: {inputs.case_id}")
        return []
    initial = _case_for(directory, outputs, inputs.initial_input, scale, seed, "none", config)
    result = MethodResult.model_validate_json(
        _read_input(directory, inputs.initial_result, outputs)
    )
    if result.status != "ok" or result.solver_status not in {"OPTIMAL", "FEASIBLE"}:
        raise ValueError(f"invalid recorded CP-SAT result: {inputs.case_id}")
    if measure(initial, "cp_sat", result).valid is not True:
        raise ValueError(f"invalid recorded CP-SAT plan: {inputs.case_id}")
    jobs = [
        MethodJob(inputs.case_id, initial, "cp_sat", result),
        MethodJob(inputs.case_id, initial, "edd"),
    ]
    for severity in SEVERITIES:
        link = inputs.events[severity]
        if link is None:
            continue
        case = _case_for(directory, outputs, link, scale, seed, severity, config)
        if case.metadata != initial.metadata or case.base != result.plan:
            raise ValueError(f"E2 input does not use the recorded E1 base: {case.case_id}")
        jobs.extend(MethodJob(inputs.case_id, case, method) for method in ("b2", "b3", "m"))
    return jobs


def _offline_config(config: S0Config) -> ExperimentConfig:
    return ExperimentConfig(
        name="p8_calibration_s0",
        mode="smoke",
        experiments=["e1", "e2"],
        scales=["s", "m", "l"],
        utilizations=[config.target_processing],
        deadline_tightness=[config.tightness],
        severities=list(SEVERITIES),
        seeds=config.seeds,
        repeats=1,
        methods={"e1": ["cp_sat", "edd"], "e2": ["b2", "b3", "m"]},
        solver=ReplanParams(
            total_budget_s=float(config.solver_seconds), num_workers=config.workers
        ),
    )


def _perform(job: MethodJob, config: ExperimentConfig, deadline: datetime) -> MethodResult:
    if job.first_result is not None:
        return job.first_result
    if datetime.now(timezone.utc) + timedelta(seconds=job.case.params.total_budget_s) > deadline:
        return MethodResult(status="skipped", plan=None, reason="s0_wall_budget")
    try:
        return execute_method(job.case, job.method, config)
    except Exception as error:
        return MethodResult(status="error", plan=None, reason=f"{type(error).__name__}: {error}")


def run_methods(store: ArtifactStore, certified_path: Path) -> Path:
    """Validate the isolated input index, run R3 methods, and publish every row."""
    certified = Run(store.root, certified_path)
    manifest = certified.manifest
    if manifest.name != CERTIFIED_RUN or manifest.status not in {"completed", "partial"}:
        raise ValueError("expected a terminal S0 certification run")
    raw_config = (certified.dir / "config.yaml").read_bytes()
    if _sha(raw_config) != manifest.config_sha256:
        raise ValueError("S0 configuration changed during input verification")
    config = parse_config(raw_config)
    start = manifest.metadata.get("budget_started_at")
    if not isinstance(start, str):
        raise ValueError("missing S0 method input provenance")
    started = datetime.fromisoformat(start)
    if started.utcoffset() is None or started > manifest.started_at:
        raise ValueError("invalid S0 budget start")
    deadline = started + timedelta(minutes=config.max_wall_minutes)
    outputs = set(manifest.outputs)
    provenance = InputProvenance.model_validate_json(
        _read_registered(certified.dir, INPUT_PROVENANCE, outputs)
    )
    input_index_sha = provenance.index_sha256
    link = FileLink(path=INPUT_INDEX, sha256=input_index_sha)
    inputs = MethodInputs.model_validate_json(_read_input(certified.dir, link, outputs))
    registered = [
        (scale, seed) for gradient, scale, seed in preregistered(config) if gradient == "R3"
    ]
    if [item.case_id for item in inputs.cases] != [
        case_id(scale, seed, "R3") for scale, seed in registered
    ]:
        raise ValueError("method inputs do not match the preregistered R3 cases")
    jobs = [
        job
        for item, (scale, seed) in zip(inputs.cases, registered, strict=True)
        for job in _work_for(certified.dir, outputs, item, scale, seed, config)
    ]
    run = store.new_run(
        "experiment",
        METHODS_RUN,
        "methods",
        config=raw_config,
        seeds=config.seeds,
        inputs=[certified.dir.relative_to(store.root).as_posix()],
        metadata={
            "budget_started_at": start,
            "certified_manifest_sha256": _sha((certified.dir / "manifest.json").read_bytes()),
            "method_inputs_index_sha256": input_index_sha,
        },
    )
    return _write_methods(run, jobs, config, deadline, manifest.status == "partial")


def _write_methods(
    run: Run, jobs: list[MethodJob], config: S0Config, deadline: datetime, partial: bool
) -> Path:
    rows = []
    files = []
    offline = _offline_config(config)
    try:
        for job in jobs:
            result = _perform(job, offline, deadline)
            row = measure(job.case, job.method, result)
            name = f"methods/rows/{row.case_id}-{row.method}.json"
            path = run.write_json(
                name,
                {
                    "case": job.case.model_dump(mode="json"),
                    "result": result.model_dump(mode="json"),
                    "row": row.model_dump(mode="json"),
                },
            )
            files.append(name)
            rows.append(
                {
                    "source_case_id": job.source_case_id,
                    "case_id": row.case_id,
                    "gradient": "R3",
                    "experiment": row.experiment,
                    "severity": row.severity,
                    "method": row.method,
                    "status": row.status,
                    "path": name,
                    "sha256": _sha(path.read_bytes()),
                    "input_sha256": row.input_sha256,
                    "event_sha256": row.event_sha256,
                }
            )
            partial = partial or result.reason == "s0_wall_budget"
        run.write_json("methods/index.json", {"schema_version": 1, "rows": rows})
        run.finish("partial" if partial else "completed", outputs=[*files, "methods/index.json"])
    except BaseException:
        run.finish("failed", outputs=files)
        raise
    return run.dir


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--certified-run", type=Path, required=True)
    args = parser.parse_args()
    print(run_methods(ArtifactStore(), args.certified_run))


if __name__ == "__main__":
    main()
