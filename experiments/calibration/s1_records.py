"""Read-only evidence links and typed S1 construction records."""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import Field

from experiments.calibration.s0_config import case_id as s0_case_id
from experiments.calibration.s0_config import parse_config as parse_s0_config
from experiments.calibration.s0_config import preregistered as s0_preregistered
from experiments.calibration.s0_schema import S0CaseRecord
from experiments.contracts import Model
from scheduler_core.io.artifacts import Run
from scheduler_core.io.paths import inside, relative_path
from scheduler_core.models import Instance, Plan
from scheduler_core.validate import validate
from simulator.log import content_hash


class S1Cell(Model):
    """One deterministic construction and its evidence, before any solve."""

    case_id: str
    source_case_id: str
    scale: str
    seed: int
    target: int
    status: Literal["INIT_PROVEN_INFEASIBLE", "INIT_NOT_CONSTRUCTED", "CONSTRUCTED"]
    bounds: dict[str, Any]
    selected_capacity: int | None = None
    instance: Instance | None = None
    reference: Plan | None = None
    alternate: Plan | None = None
    regions: list[dict[str, Any]] = Field(default_factory=list)
    attempts: list[dict[str, Any]] = Field(default_factory=list)
    reserved_hot_tasks: list[str] = Field(default_factory=list)


@dataclass(frozen=True)
class S1Donors:
    """Validated S0 source and its nine R3 records."""

    run: Run
    manifest_sha256: str
    index_sha256: str
    records: dict[tuple[str, int], S0CaseRecord]


def sha256_file(path: Path) -> str:
    """Hash the actual file bytes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _unique_fields(items: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"duplicate evidence key: {key}")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise ValueError(f"invalid evidence JSON constant: {value}")


def _read_registered(run: Run, path: str, outputs: set[str]) -> bytes:
    target = run.dir / relative_path(path)
    if path not in outputs:
        raise ValueError(f"unregistered evidence file: {path}")
    inside(run.dir, target)
    return target.read_bytes()


def _decode(raw: bytes) -> Any:
    return json.loads(raw, object_pairs_hook=_unique_fields, parse_constant=_reject_constant)


def read_evidence(run: Run, path: str, sha: str | None = None) -> Any:
    """Read registered JSON under an explicit run, checking raw bytes when linked."""
    raw = _read_registered(run, path, set(run.manifest.outputs))
    if sha is not None and hashlib.sha256(raw).hexdigest() != sha:
        raise ValueError(f"evidence hash mismatch: {path}")
    return _decode(raw)


def load_donors(root: Path, path: Path) -> S1Donors:
    """Reopen the accepted S0 cohort and revalidate both donor witnesses."""
    run = Run(root, path)
    manifest = run.manifest
    if (
        manifest.kind != "experiment"
        or manifest.name != "p8-calibration-s0"
        or manifest.status != "completed"
    ):
        raise ValueError("expected a completed S0 construction run")
    config = parse_s0_config((run.dir / "config.yaml").read_bytes())
    outputs = set(manifest.outputs)
    raw_index = _read_registered(run, "cases/index.json", outputs)
    index = _decode(raw_index)
    scope = s0_preregistered(config)
    if index.get("schema_version") != 1 or [entry["case_id"] for entry in index["cases"]] != [
        s0_case_id(scale, seed, grade) for grade, scale, seed in scope
    ]:
        raise ValueError("unexpected S0 source coverage")
    records: dict[tuple[str, int], S0CaseRecord] = {}
    for entry, (grade, scale, seed) in zip(index["cases"], scope, strict=True):
        if grade != "R3":
            continue
        expected_path = f"cases/{entry['case_id']}.json"
        if entry["path"] != expected_path or entry["status"] != "ACCEPTED":
            raise ValueError(f"unaccepted R3 source: {entry['case_id']}")
        raw = _read_registered(run, expected_path, outputs)
        if hashlib.sha256(raw).hexdigest() != entry["sha256"]:
            raise ValueError(f"R3 source hash mismatch: {entry['case_id']}")
        record = S0CaseRecord.model_validate(_decode(raw))
        if (record.case_id, record.scale, record.seed, record.gradient, record.status) != (
            entry["case_id"],
            scale,
            seed,
            grade,
            "ACCEPTED",
        ):
            raise ValueError(f"unexpected R3 source identity: {record.case_id}")
        _validate_donor(record)
        records[(scale, seed)] = record
    return S1Donors(
        run, sha256_file(run.dir / "manifest.json"), hashlib.sha256(raw_index).hexdigest(), records
    )


def _validate_donor(record: S0CaseRecord) -> None:
    instance, reference, alternate = record.instance, record.reference, record.alternate
    if instance is None or reference is None or alternate is None:
        raise ValueError(f"missing R3 source plans: {record.case_id}")
    if content_hash(instance) != record.instance_sha256 or not all(
        validate(instance, plan).passed for plan in (reference, alternate)
    ):
        raise ValueError(f"invalid R3 source evidence: {record.case_id}")
