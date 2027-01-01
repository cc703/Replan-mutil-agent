"""Validate and bind immutable evidence before continuing a partial shard."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from experiments.calibration.matrix_source_session import _SourceSession
from experiments.calibration.s0_schema import S0CaseRecord
from experiments.calibration.s1_records import read_evidence, sha256_file
from scheduler_core.io.artifacts import Run


@dataclass(frozen=True)
class ResumeEvidence:
    """Audited prior shard and immutable identifiers for its successor."""

    metadata: dict[str, str]
    provenance: dict[str, Any]
    records: dict[str, dict[str, Any]]
    outcomes: dict[str, dict[str, Any]]
    donors: dict[tuple[str, int], S0CaseRecord]


def load_resume(
    root: Path, path: Path, config: Path, paths: dict[str, Path], hashes: dict[str, Any]
) -> ResumeEvidence:
    """Recheck a complete partial archive before resuming from its captured bytes."""
    return _load_resume(root, path, config, paths, hashes, None)


def _load_resume(
    root: Path,
    path: Path,
    config: Path,
    paths: dict[str, Path],
    hashes: dict[str, Any],
    session: _SourceSession | None,
) -> ResumeEvidence:
    """Reject incomplete, mismatched, tampered, or unaudited prior runs."""
    from experiments.calibration.matrix_audit import _audit_bound, _coverage_view, _sources

    root, path = root.absolute(), path.absolute()
    with _coverage_view(root, path, session) as (mirror, shard):
        run = Run(mirror, shard)
        if run.manifest.status != "partial":
            raise ValueError("resume requires a complete-index partial matrix run")
        bound = _sources(run.manifest, session)
        _audit_bound(mirror, shard, root, set(), bound)
        evidence = _read_resume(run, path, config, paths, hashes)
        bound.verify()
    return evidence


def _read_resume(
    run: Run, path: Path, config: Path, paths: dict[str, Path], hashes: dict[str, Any]
) -> ResumeEvidence:
    manifest = run.manifest
    if manifest.name != "matrix-calibration" or manifest.status != "partial":
        raise ValueError("resume requires a complete-index partial matrix run")
    if (run.dir / "config.yaml").read_bytes() != config.read_bytes():
        raise ValueError("resume config differs")
    for key, value in paths.items():
        if manifest.metadata.get(f"source_{key}_path") != str(value):
            raise ValueError("resume sources differ")
    for key, digest in hashes.items():
        if manifest.metadata.get(f"source_{key}_manifest_sha256") != digest:
            raise ValueError("resume source hash differs")
    manifest_hash = sha256_file(run.dir / "manifest.json")
    index_hash = sha256_file(run.dir / "coverage/index.json")
    index = read_evidence(run, "coverage/index.json", index_hash)
    records, outcomes, donors = {}, {}, {}
    for entry in index["cells"]:
        cid = entry["case_id"]
        records[cid] = read_evidence(
            run, **{"path": entry["cell"]["path"], "sha": entry["cell"]["sha256"]}
        )
        outcomes[cid] = read_evidence(
            run, **{"path": entry["outcome"]["path"], "sha": entry["outcome"]["sha256"]}
        )
        source = records[cid].get("source_link")
        if source and source["archive"] == "this_run":
            donor = S0CaseRecord.model_validate(
                read_evidence(run, source["path"], source["sha256"])
            )
            donors[(donor.scale, donor.seed)] = donor
    metadata = {
        "resume_run_path": str(path),
        "resume_manifest_sha256": manifest_hash,
        "resume_index_sha256": index_hash,
    }
    provenance = {
        "schema_version": 1,
        "run_path": str(path),
        "manifest_sha256": manifest_hash,
        "index_sha256": index_hash,
        "cells": index["cells"],
    }
    return ResumeEvidence(metadata, provenance, records, outcomes, donors)
