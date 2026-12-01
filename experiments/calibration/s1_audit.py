"""Read-only audit of the preregistered S1 coverage archive."""

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from experiments.calibration.s0_audit import check_run
from experiments.calibration.s1_config import cell_id, parse_config, preregistered
from experiments.calibration.s1_records import S1Cell, load_donors, read_evidence, sha256_file
from scheduler_core.io.artifacts import Run
from scheduler_core.models import Plan
from scheduler_core.validate import validate

LEVELS = ("light", "medium", "heavy")


def check_index(index: dict[str, Any], scope: tuple[tuple[str, int, int], ...]) -> None:
    """Require exactly the preregistered identities, paths and ordering."""
    if set(index) != {"schema_version", "cells"} or index["schema_version"] != 1:
        raise ValueError("invalid coverage index")
    links = index["cells"]
    if not isinstance(links, list) or len(links) != len(scope):
        raise ValueError("incomplete coverage index")
    for link, (scale, seed, target) in zip(links, scope, strict=True):
        cid = cell_id(scale, seed, target)
        if set(link) != {"case_id", "cell", "outcome"} or link["case_id"] != cid:
            raise ValueError("coverage identity or ordering mismatch")
        for kind in ("cell", "outcome"):
            value = link[kind]
            if set(value) != {"path", "sha256"} or value["path"] != f"coverage/{kind}s/{cid}.json":
                raise ValueError("coverage link mismatch")


def check_rows(rows: Any, expected: list[dict[str, Any]]) -> None:
    """Require all 54 rows, in order, to agree with their archived outcomes."""
    if not isinstance(rows, list) or len(rows) != 54 or rows != expected:
        raise ValueError("coverage rows or denominator mismatch")


def audit(root: Path, source: Path, coverage: Path) -> dict[str, Any]:
    """Reconstruct every cell and replay event selection without solving."""
    from experiments.calibration.s1_cells import build_cell
    from experiments.calibration.s1_classify import replay_event, unavailable_events

    root, source, coverage = root.absolute(), source.absolute(), coverage.absolute()
    donors = load_donors(root, source)
    manifest = check_run(root, coverage)
    if manifest.name != "p8-calibration-s1-coverage" or manifest.status not in (
        "completed",
        "partial",
    ):
        raise ValueError("unexpected coverage run")
    if manifest.inputs != [source.relative_to(root).as_posix()] or (
        manifest.metadata.get("s0_manifest_sha256") != donors.manifest_sha256
        or manifest.metadata.get("s0_index_sha256") != donors.index_sha256
    ):
        raise ValueError("source provenance mismatch")
    config = parse_config((coverage / "config.yaml").read_bytes())
    scope = preregistered(config)
    run = Run(root, coverage)
    index = read_evidence(run, "coverage/index.json")
    check_index(index, scope)
    rows: list[dict[str, Any]] = []
    for link, (scale, seed, target) in zip(index["cells"], scope, strict=True):
        cid = link["case_id"]
        cell = build_cell(donors.records[(scale, seed)], target, config)
        if (
            S1Cell.model_validate(read_evidence(run, link["cell"]["path"], link["cell"]["sha256"]))
            != cell
        ):
            raise ValueError(f"construction mismatch: {cid}")
        outcome = read_evidence(run, link["outcome"]["path"], link["outcome"]["sha256"])
        if set(outcome) != {"case_id", "initial", "events"} or outcome["case_id"] != cid:
            raise ValueError(f"outcome identity mismatch: {cid}")
        initial = outcome["initial"]
        if set(initial) != {"status", "result", "validation"}:
            raise ValueError(f"initial record mismatch: {cid}")
        if cell.status != "CONSTRUCTED" and (
            initial["status"] != cell.status
            or initial["result"] is not None
            or initial["validation"] is not None
        ):
            raise ValueError(f"initial construction status mismatch: {cid}")
        if cell.status == "CONSTRUCTED":
            if initial["status"] in (
                "INVALID_BASELINE",
                "INFEASIBLE_WITNESS_CONFLICT",
                "INFEASIBLE",
            ):
                raise ValueError(f"contradictory baseline: {cid}")
            if initial["result"] is None:
                if initial["status"] != "BUDGET_EXHAUSTED" or initial["validation"] is not None:
                    raise ValueError(f"missing baseline result: {cid}")
            elif initial["status"] != "certified" and (
                initial["status"] != initial["result"]["status"]
                or initial["validation"] is not None
            ):
                raise ValueError(f"baseline status mismatch: {cid}")
        base = None
        result = initial["result"]
        if result is not None and result.get("plan") is not None:
            base = Plan.model_validate(result["plan"])
            if cell.instance is None:
                raise ValueError(f"missing instance: {cid}")
            report = validate(cell.instance, base)
            if (
                initial["validation"] != report.model_dump(mode="json")
                or (initial["status"] == "certified") != report.passed
            ):
                raise ValueError(f"baseline validation mismatch: {cid}")
            if initial["status"] == "certified" and result["status"] not in ("FEASIBLE", "OPTIMAL"):
                raise ValueError(f"baseline solver status mismatch: {cid}")
        elif initial["status"] == "certified":
            raise ValueError(f"missing certified baseline: {cid}")
        events = outcome["events"]
        if set(events) != set(LEVELS):
            raise ValueError(f"missing event severity: {cid}")
        for level in LEVELS:
            if initial["status"] == "certified":
                if base is None or cell.instance is None:
                    raise ValueError(f"missing baseline or instance: {cid}")
                saved = events[level]
                limit = (
                    saved["scanned"]
                    if saved["status"] == "BUDGET_EXHAUSTED"
                    else config.candidate_limit
                )
                if not 0 <= limit <= config.candidate_limit:
                    raise ValueError("invalid candidate count")
                expected = replay_event(cell, base, level, limit)
                if saved["status"] == "BUDGET_EXHAUSTED":
                    if expected["status"] == "ACCEPTED":
                        raise ValueError("budget row hides accepted event")
                    expected["status"] = "BUDGET_EXHAUSTED"
            else:
                status = initial["status"]
                unavailable = (
                    "INIT_NOT_CONSTRUCTED"
                    if status == "INIT_NOT_CONSTRUCTED"
                    else (
                        "BUDGET_EXHAUSTED"
                        if status == "BUDGET_EXHAUSTED"
                        else "NOT_APPLICABLE_INIT"
                    )
                )
                expected = unavailable_events(unavailable)[level]
            if events[level] != expected:
                raise ValueError(f"event replay mismatch: {cid}/{level}")
            rows.append(
                {
                    "case_id": cid,
                    "scale": scale,
                    "seed": seed,
                    "target": target,
                    "severity": level,
                    **events[level],
                }
            )
    check_rows(read_evidence(run, "coverage/rows.json"), rows)
    if any(row["status"] == "BUDGET_EXHAUSTED" for row in rows) and manifest.status != "partial":
        raise ValueError("budget exhaustion requires partial manifest")
    counts = {
        str(target): dict(Counter(row["status"] for row in rows if row["target"] == target))
        for target in config.targets
    }
    return {
        "cells": len(scope),
        "rows": len(rows),
        "status_by_target": counts,
        "manifest_sha256": sha256_file(coverage / "manifest.json"),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--s0-cases-run", type=Path, required=True)
    parser.add_argument("--coverage-run", type=Path, required=True)
    args = parser.parse_args()
    print(
        json.dumps(
            audit(Path("artifacts"), args.s0_cases_run, args.coverage_run),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
