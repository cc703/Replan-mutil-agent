"""Replay S2 coverage archives from their explicitly specified sources."""

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from experiments.calibration.s0_audit import check_run
from experiments.calibration.s0_events import candidates
from experiments.calibration.s1_records import S1Cell, read_evidence, sha256_file
from experiments.calibration.s2_cells import make_cell
from experiments.calibration.s2_classify import LEVELS, replay_event, unavailable_events
from experiments.calibration.s2_config import cell_id, parse_config, preregistered
from experiments.calibration.s2_records import load_sources
from scheduler_core.io.artifacts import ArtifactStore, Run
from scheduler_core.models import Plan
from scheduler_core.validate import validate


def check_index(index: dict[str, Any]) -> None:
    """Require exact registered identities, order, and canonical paths."""
    if set(index) != {"schema_version", "cells"} or index["schema_version"] != 1:
        raise ValueError("invalid index")
    links = index["cells"]
    if not isinstance(links, list) or len(links) != len(preregistered()):
        raise ValueError("incomplete index")
    for link, (load, tightness, scale, seed) in zip(links, preregistered(), strict=True):
        cid = cell_id(load, tightness, scale, seed)
        if set(link) != {"case_id", "cell", "outcome"} or link["case_id"] != cid:
            raise ValueError("index identity mismatch")
        for kind in ("cell", "outcome"):
            value = link[kind]
            if set(value) != {"path", "sha256"} or value["path"] != f"coverage/{kind}s/{cid}.json":
                raise ValueError("index link mismatch")


def check_initial(initial: dict[str, Any], cell: S1Cell) -> Plan | None:
    """Validate the archived solver status and independently validate its plan."""
    if set(initial) != {"status", "result", "validation"}:
        raise ValueError("invalid initial record")
    status, result = initial["status"], initial["result"]
    if status in {"INVALID_BASELINE", "INFEASIBLE_WITNESS_CONFLICT", "INFEASIBLE"}:
        raise ValueError("initial contradicts valid reference")
    if result is None:
        if status != "BUDGET_EXHAUSTED" or initial["validation"] is not None:
            raise ValueError("missing initial result")
        return None
    if result.get("plan") is None:
        if (
            status != result.get("status")
            or status not in {"UNKNOWN", "MODEL_INVALID"}
            or initial["validation"] is not None
        ):
            raise ValueError("invalid unresolved initial")
        return None
    base = Plan.model_validate(result["plan"])
    if cell.instance is None:
        raise ValueError("missing initial instance")
    report = validate(cell.instance, base)
    if status != "certified" or result.get("status") not in {"FEASIBLE", "OPTIMAL"}:
        raise ValueError("invalid certified status")
    if not report.passed or initial["validation"] != report.model_dump(mode="json"):
        raise ValueError("initial validation mismatch")
    return base


def check_scanned(scanned: Any, candidate_count: int, limit: int, budget: bool) -> None:
    """Reject invalid counts and budget claims after the enumerated prefix is exhausted."""
    if type(scanned) is not int or not 0 <= scanned <= min(candidate_count, limit):
        raise ValueError("invalid scanned prefix")
    if budget and scanned >= min(candidate_count, limit):
        raise ValueError("budget claimed after candidate prefix exhausted")


def audit(root: Path, s0: Path, s1: Path, coverage: Path) -> dict[str, Any]:
    """Reconstruct all cells and replay the recorded candidate prefixes without solving."""
    root, s0, s1, coverage = (p.absolute() for p in (root, s0, s1, coverage))
    first, second, provenance = load_sources(root, s0, s1)
    manifest = check_run(root, coverage)
    if manifest.name != "p8-calibration-s2-coverage":
        raise ValueError("unexpected run")
    if manifest.inputs != [s0.relative_to(root).as_posix(), s1.relative_to(root).as_posix()]:
        raise ValueError("source paths mismatch")
    if any(manifest.metadata.get(k) != v for k, v in provenance["metadata"].items()):
        raise ValueError("source hashes mismatch")
    config = parse_config((coverage / "config.yaml").read_bytes())
    run = Run(root, coverage)
    index = read_evidence(run, "coverage/index.json")
    check_index(index)
    rows = []
    partial = False
    initials: Counter[tuple[int, int, str]] = Counter()
    for link, (load, tightness, scale, seed) in zip(index["cells"], preregistered(), strict=True):
        cid = link["case_id"]
        donor = (first if load == 60 else second)[(scale, seed)]
        expected = make_cell(donor, load, tightness, provenance["hashes"][(load, scale, seed)])
        record = read_evidence(run, link["cell"]["path"], link["cell"]["sha256"])
        cell = S1Cell.model_validate(record["cell"])
        if S1Cell.model_validate(expected["cell"]) != cell or {
            k: v for k, v in record.items() if k != "cell"
        } != {k: v for k, v in expected.items() if k != "cell"}:
            raise ValueError(f"cell reconstruction mismatch: {cid}")
        outcome = read_evidence(run, link["outcome"]["path"], link["outcome"]["sha256"])
        if set(outcome) != {"case_id", "initial", "events"} or outcome["case_id"] != cid:
            raise ValueError(f"outcome identity mismatch: {cid}")
        initial = outcome["initial"]
        base = check_initial(initial, cell)
        initials[(load, tightness, initial["status"])] += 1
        events = outcome["events"]
        if set(events) != set(LEVELS):
            raise ValueError("severity set mismatch")
        for level in LEVELS:
            saved = events[level]
            if base is None:
                expected_event = unavailable_events("INIT_UNRESOLVED")[level]
            else:
                budget = saved["status"] == "BUDGET_EXHAUSTED"
                check_scanned(
                    saved["scanned"],
                    len(candidates(base, cell.regions)),
                    config["candidate_limit"],
                    budget,
                )
                limit = saved["scanned"] if budget else config["candidate_limit"]
                expected_event = replay_event(cell, base, level, limit)
                if budget:
                    if expected_event["status"] == "ACCEPTED":
                        raise ValueError("budget hides accepted event")
                    expected_event["status"] = "BUDGET_EXHAUSTED"
            if saved != expected_event:
                raise ValueError(f"event replay mismatch: {cid}/{level}")
            partial |= saved["status"] == "BUDGET_EXHAUSTED"
            rows.append(
                {
                    "case_id": cid,
                    "load": load,
                    "tightness": tightness,
                    "scale": scale,
                    "seed": seed,
                    "severity": level,
                    **saved,
                }
            )
        partial |= initial["status"] == "BUDGET_EXHAUSTED"
    if read_evidence(run, "coverage/rows.json") != rows:
        raise ValueError("rows mismatch")
    if partial != (manifest.status == "partial"):
        raise ValueError("manifest budget status mismatch")
    summary = {}
    for load in (60, 80):
        for tightness in (50, 75):
            subset = [r for r in rows if r["load"] == load and r["tightness"] == tightness]
            summary[f"{load}-{tightness}"] = {
                "denominator": 9,
                "certified_initial": initials[(load, tightness, "certified")],
                "accepted": {
                    level: sum(r["status"] == "ACCEPTED" for r in subset if r["severity"] == level)
                    for level in LEVELS
                },
            }
    return {
        "cells": 36,
        "rows": len(rows),
        "summary": summary,
        "coverage_manifest_sha256": sha256_file(coverage / "manifest.json"),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--s0-cases-run", type=Path, required=True)
    parser.add_argument("--s1-coverage-run", type=Path, required=True)
    parser.add_argument("--coverage-run", type=Path, required=True)
    args = parser.parse_args()
    root = Path("artifacts").absolute()
    result = audit(root, args.s0_cases_run, args.s1_coverage_run, args.coverage_run)
    run = ArtifactStore(root).new_run(
        "experiment",
        "p8-calibration-s2-audit",
        "audit",
        config=(args.coverage_run / "config.yaml").read_bytes(),
        inputs=[
            p.absolute().relative_to(root).as_posix()
            for p in (args.s0_cases_run, args.s1_coverage_run, args.coverage_run)
        ],
    )
    run.write_json("audit/report.json", result)
    run.finish("completed", outputs=["audit/report.json"])
    print(json.dumps({"audit_run": str(run.dir), **result}, indent=2))


if __name__ == "__main__":
    main()
