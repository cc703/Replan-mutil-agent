"""Recheck source, frozen input and method evidence without calling a solver."""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

from experiments.calibration import s1_audit, s2_audit
from experiments.calibration.method_inputs import check_config
from experiments.calibration.s0_audit import check_run, checked_file, digest, read_json
from experiments.calibration.s1_records import S1Cell, read_evidence
from experiments.cases import _post
from experiments.contracts import Case, MethodResult, ResultRow
from experiments.metrics import measure
from scheduler_core.io.artifacts import Run
from scheduler_core.models import DeviceOutage, Plan, ReplanParams
from scheduler_core.validate import validate
from simulator.log import content_hash

LEVELS = ("light", "medium", "heavy")


def _linked(run: Run, link: dict[str, str]) -> Any:
    if set(link) != {"path", "sha256"} or link["path"] not in run.manifest.outputs:
        raise ValueError("unregistered evidence link")
    return checked_file(run.dir, link["path"], link["sha256"])


def source_jobs(
    root: Path, s1: Path, s2: Path, inputs: Path
) -> tuple[dict[str, Any], dict[tuple[str, str], tuple[Case, Any]]]:
    """Reconstruct all exported Cases from archived outcomes, not method results."""
    frozen = Run(root, inputs)
    index = read_json(inputs, "inputs/index.json")
    if set(index) != {"schema_version", "cells"} or index["schema_version"] != 1:
        raise ValueError("invalid input index")
    expected: list[tuple[Path, dict[str, Any]]] = []
    for path in (s1, s2):
        source = Run(root, path)
        expected.extend(
            (path, link) for link in read_evidence(source, "coverage/index.json")["cells"]
        )
    if len(index["cells"]) != 54 or len(expected) != 54:
        raise ValueError("incomplete source cells")
    if len({entry["case_id"] for entry in index["cells"]}) != 54:
        raise ValueError("duplicate source cells")
    jobs: dict[tuple[str, str], tuple[Case, Any]] = {}
    input_outputs = {"inputs/index.json"}
    for entry, (source_path, link) in zip(index["cells"], expected, strict=True):
        if set(entry) != {
            "case_id",
            "load",
            "tightness",
            "initial_status",
            "initial",
            "events",
            "source",
        }:
            raise ValueError("unexpected input index fields")
        cid = link["case_id"]
        if entry["case_id"] != cid or entry["source"] != {
            "run": source_path.relative_to(root).as_posix(),
            **link,
        }:
            raise ValueError("source identity mismatch")
        source = Run(root, source_path)
        raw = read_evidence(source, link["cell"]["path"], link["cell"]["sha256"])
        outcome = read_evidence(source, link["outcome"]["path"], link["outcome"]["sha256"])
        cell = S1Cell.model_validate(raw["cell"] if source_path == s2 else raw)
        load, tightness = (
            (raw["load"], raw["tightness"]) if source_path == s2 else (cell.target, 25)
        )
        if (entry["load"], entry["tightness"], entry["initial_status"]) != (
            load,
            tightness,
            outcome["initial"]["status"],
        ):
            raise ValueError("source classification mismatch")
        if set(entry["events"]) != set(LEVELS):
            raise ValueError("event registration mismatch")
        if cell.instance is None:
            if entry["initial"] is not None:
                raise ValueError("initial without instance")
            case = None
        else:
            input_outputs.add(entry["initial"]["path"])
            payload = _linked(frozen, entry["initial"])
            if (
                set(payload) != {"case", "first_result"}
                or payload["first_result"] != outcome["initial"]["result"]
            ):
                raise ValueError("initial result differs from source")
            case = Case.model_validate(payload["case"])
            metadata = {
                "utilization": load / 100,
                "deadline_tightness": tightness / 100,
                "source_case_id": cid,
                "source_instance_sha256": content_hash(cell.instance),
            }
            if (
                case.case_id != cid
                or case.experiment != "e1"
                or case.instance != cell.instance
                or case.metadata != metadata
                or case.base is not None
                or case.events
                or case.context is not None
                or case.scale != cell.scale.lower()
                or case.seed != cell.seed
                or case.repeat != 0
                or case.factor != "method"
                or case.factor_value != "default"
                or case.severity != "none"
                or case.slot_minutes != cell.instance.axis.slot_minutes
                or case.failure is not None
                or case.params != ReplanParams(seed=cell.seed, total_budget_s=10, num_workers=8)
            ):
                raise ValueError("initial Case differs from frozen source")
            if payload["first_result"] is not None:
                jobs[(cid, "cp_sat")] = (case, payload["first_result"])
            jobs[(cid, "edd")] = (case, None)
        for level in LEVELS:
            item, source_event = entry["events"][level], outcome["events"][level]
            if set(item) != {"status", "input"} or item["status"] != source_event["status"]:
                raise ValueError("event status differs from source")
            if source_event["status"] != "ACCEPTED":
                if item["input"] is not None:
                    raise ValueError("unaccepted event exported")
                continue
            if case is None or outcome["initial"]["status"] != "certified":
                raise ValueError("event without certified initial")
            base = Plan.model_validate(outcome["initial"]["result"]["plan"])
            event = DeviceOutage.model_validate(source_event["event"])
            template = case.model_copy(
                update={
                    "case_id": f"{cid}-{level}",
                    "experiment": "e2",
                    "severity": level,
                    "base": base,
                }
            )
            input_outputs.add(item["input"]["path"])
            exported = Case.model_validate(_linked(frozen, item["input"]))
            if exported != _post(template, event):
                raise ValueError("exported event differs from source")
            witness = Plan.model_validate(source_event["witness"])
            if not validate(exported.instance, witness, base=base, context=exported.context).passed:
                raise ValueError("source witness fails independent validation")
            for method in ("b2", "b3", "m"):
                jobs[(exported.case_id, method)] = (exported, None)
    if set(frozen.manifest.outputs) != input_outputs:
        raise ValueError("unexpected method input files")
    if len(jobs) != sum(
        (e["initial"] is not None)
        + (e["initial"] is not None and _linked(frozen, e["initial"])["first_result"] is not None)
        + 3 * sum(e["events"][level]["input"] is not None for level in LEVELS)
        for e in index["cells"]
    ):
        raise ValueError("duplicate input jobs")
    return index, jobs


def audit(root: Path, s0: Path, s1: Path, s2: Path, inputs: Path, methods: Path) -> dict[str, Any]:
    """Verify every registered attempt, pending job and source relationship."""
    root, s0, s1, s2, inputs, methods = (p.absolute() for p in (root, s0, s1, s2, inputs, methods))
    s1_audit.audit(root, s0, s1)
    s2_audit.audit(root, s0, s1, s2)
    im, mm = check_run(root, inputs), check_run(root, methods)
    check_config((inputs / "config.yaml").read_bytes())
    if (inputs / "config.yaml").read_bytes() != (methods / "config.yaml").read_bytes():
        raise ValueError("method configuration differs from frozen input")
    if im.name != "p8-calibration-method-inputs" or mm.name != "p8-calibration-methods":
        raise ValueError("unexpected run names")
    if im.inputs != [p.relative_to(root).as_posix() for p in (s0, s1, s2)] or any(
        im.metadata.get(f"s{i}_manifest_sha256") != digest(p / "manifest.json")
        for i, p in enumerate((s0, s1, s2))
    ):
        raise ValueError("source provenance mismatch")
    if (
        mm.inputs != [inputs.relative_to(root).as_posix()]
        or mm.metadata.get("input_manifest_sha256") != digest(inputs / "manifest.json")
        or mm.metadata.get("input_index_sha256") != digest(inputs / "inputs/index.json")
    ):
        raise ValueError("input provenance mismatch")
    index, jobs = source_jobs(root, s1, s2, inputs)
    if read_json(methods, "methods/coverage.json") != index:
        raise ValueError("coverage mismatch")
    listing = read_json(methods, "methods/index.json")
    if set(listing) != {"schema_version", "rows", "pending"} or listing["schema_version"] != 1:
        raise ValueError("invalid methods index")
    seen: set[tuple[str, str]] = set()
    rows = []
    for record in listing["rows"]:
        key = (record["case_id"], record["method"])
        if key in seen or key not in jobs:
            raise ValueError("duplicate or unregistered method")
        seen.add(key)
        case, first = jobs[key]
        data = _linked(Run(root, methods), {"path": record["path"], "sha256": record["sha256"]})
        actual_case = Case.model_validate(data["case"])
        result, row = (
            MethodResult.model_validate(data["result"]),
            ResultRow.model_validate(data["row"]),
        )
        if (
            actual_case != case
            or result.extras.get("case_metadata") != case.metadata
            or record["source_case_id"] != case.metadata["source_case_id"]
            or row != measure(case, key[1], result)
        ):
            raise ValueError("method row or case mismatch")
        if (record["input_sha256"], record["event_sha256"]) != (row.input_sha256, row.event_sha256):
            raise ValueError("row hashes mismatch")
        validation = (
            validate(case.instance, result.plan, base=case.base, context=case.context).model_dump(
                mode="json"
            )
            if result.plan
            else None
        )
        if data["validation"] != validation:
            raise ValueError("validation mismatch")
        if key[1] == "cp_sat":
            if first is None:
                raise ValueError("missing original CP-SAT result")
            original = MethodResult(
                status="ok" if first["plan"] else "no_plan",
                plan=Plan.model_validate(first["plan"]) if first["plan"] else None,
                solver_status=first["status"],
                gap=first["gap"],
                elapsed_s=first["wall_seconds"],
                reason="; ".join(first["reasons"]) or None,
                extras={"reused_original_result": True, "case_metadata": case.metadata},
            )
            if result != original:
                raise ValueError("original CP-SAT result mismatch")
        rows.append(row)
    for pending in listing["pending"]:
        key = (pending["case_id"], pending["method"])
        if (
            key in seen
            or key not in jobs
            or key[1] == "cp_sat"
            or pending["source_case_id"] != jobs[key][0].metadata["source_case_id"]
        ):
            raise ValueError("invalid pending job")
        seen.add(key)
    if seen != set(jobs) or bool(listing["pending"]) != (mm.status == "partial"):
        raise ValueError("attempts and pending do not cover jobs")
    with (methods / "raw/results.csv").open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != list(ResultRow.model_fields):
            raise ValueError("CSV columns mismatch")
        actual = list(reader)
    expected_csv = [
        {k: "" if v is None else str(v) for k, v in row.model_dump(mode="json").items()}
        for row in rows
    ]
    if actual != expected_csv:
        raise ValueError("CSV differs from archived rows")
    return {
        "cells": len(index["cells"]),
        "jobs": len(jobs),
        "attempted": len(rows),
        "pending": len(listing["pending"]),
        "statuses": dict(Counter(r.status for r in rows)),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("s0-cases-run", "s1-coverage-run", "s2-coverage-run", "inputs-run", "methods-run"):
        parser.add_argument(f"--{arg}", required=True, type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            audit(
                Path("artifacts"),
                args.s0_cases_run,
                args.s1_coverage_run,
                args.s2_coverage_run,
                args.inputs_run,
                args.methods_run,
            ),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
