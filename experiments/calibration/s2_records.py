"""Validated explicit donor archives for S2."""

from pathlib import Path
from typing import Any

from experiments.calibration.s0_audit import check_run
from experiments.calibration.s0_schema import S0CaseRecord
from experiments.calibration.s1_audit import audit, check_index
from experiments.calibration.s1_config import parse_config, preregistered
from experiments.calibration.s1_records import S1Cell, load_donors, read_evidence, sha256_file
from scheduler_core.io.artifacts import Run


def load_sources(
    root: Path, s0: Path, s1: Path
) -> tuple[dict[tuple[str, int], S0CaseRecord], dict[tuple[str, int], S1Cell], dict[str, Any]]:
    """Check both completed runs and return frozen donors with source byte hashes."""
    root, s0, s1 = root.absolute(), s0.absolute(), s1.absolute()
    first = load_donors(root, s0)
    if check_run(root, s0).status != "completed" or check_run(root, s1).status != "completed":
        raise ValueError("sources must be completed")
    audit(root, s0, s1)
    run = Run(root, s1)
    scope = preregistered(parse_config((s1 / "config.yaml").read_bytes()))
    index = read_evidence(run, "coverage/index.json")
    check_index(index, scope)
    second = {}
    hashes = {}
    for link, (scale, seed, target) in zip(index["cells"], scope, strict=True):
        cell = S1Cell.model_validate(
            read_evidence(run, link["cell"]["path"], link["cell"]["sha256"])
        )
        if target == 80:
            if (
                cell.status != "CONSTRUCTED"
                or cell.source_case_id != first.records[(scale, seed)].case_id
            ):
                raise ValueError("invalid S1 donor relationship")
            second[(scale, seed)] = cell
            hashes[(80, scale, seed)] = link["cell"]["sha256"]
    for key, donor in first.records.items():
        hashes[(60, *key)] = sha256_file(s0 / "cases" / f"{donor.case_id}.json")
    metadata = {
        "s0_manifest_sha256": sha256_file(s0 / "manifest.json"),
        "s0_index_sha256": sha256_file(s0 / "cases/index.json"),
        "s1_manifest_sha256": sha256_file(s1 / "manifest.json"),
        "s1_index_sha256": sha256_file(s1 / "coverage/index.json"),
    }
    return first.records, second, {"hashes": hashes, "metadata": metadata}
