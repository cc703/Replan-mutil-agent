"""Freeze independently audited calibration inputs for offline methods."""

import argparse
from pathlib import Path
from typing import Any

import yaml
from experiments.calibration import s1_audit, s2_audit
from experiments.calibration.s1_records import S1Cell, read_evidence, sha256_file
from experiments.cases import _post
from experiments.contracts import Case
from scheduler_core.io.artifacts import ArtifactStore, Run
from scheduler_core.models import DeviceOutage, Plan, ReplanParams
from simulator.log import content_hash

LEVELS = ("light", "medium", "heavy")


def check_config(raw: bytes) -> None:
    """Reject any change to the approved one-run calibration settings."""
    expected = {
        "mode": "smoke",
        "scales": ["S", "M", "L"],
        "seeds": [0, 1, 2],
        "repeats": 1,
        "methods": {"e1": ["cp_sat", "edd"], "e2": ["b2", "b3", "m"]},
        "solver_seconds": 10,
        "workers": 8,
        "max_wall_minutes": 180,
    }
    if yaml.safe_load(raw) != expected:
        raise ValueError("methods configuration differs from preregistration")


def export(root: Path, s0: Path, s1: Path, s2: Path, config: Path) -> Path:
    """Audit source archives and export only method-facing data."""
    root, s0, s1, s2 = (p.absolute() for p in (root, s0, s1, s2))
    raw_config = config.read_bytes()
    check_config(raw_config)
    s1_audit.audit(root, s0, s1)
    s2_audit.audit(root, s0, s1, s2)
    run = ArtifactStore(root).new_run(
        "experiment",
        "p8-calibration-method-inputs",
        "export",
        config=raw_config,
        seeds=[0, 1, 2],
        inputs=[p.relative_to(root).as_posix() for p in (s0, s1, s2)],
        metadata={
            f"s{i}_manifest_sha256": sha256_file(p / "manifest.json")
            for i, p in enumerate((s0, s1, s2))
        },
    )
    outputs: list[str] = []
    entries: list[dict[str, Any]] = []

    def save(name: str, data: Any) -> dict[str, str]:
        path = run.write_json(name, data)
        outputs.append(name)
        return {"path": name, "sha256": sha256_file(path)}

    try:
        for source in (s1, s2):
            source_run = Run(root, source)
            index = read_evidence(source_run, "coverage/index.json")
            for link in index["cells"]:
                raw = read_evidence(source_run, link["cell"]["path"], link["cell"]["sha256"])
                outcome = read_evidence(
                    source_run, link["outcome"]["path"], link["outcome"]["sha256"]
                )
                is_s2 = source == s2
                cell = S1Cell.model_validate(raw["cell"] if is_s2 else raw)
                load = raw["load"] if is_s2 else cell.target
                tightness = raw["tightness"] if is_s2 else 25
                entry: dict[str, Any] = {
                    "case_id": link["case_id"],
                    "load": load,
                    "tightness": tightness,
                    "initial_status": outcome["initial"]["status"],
                    "initial": None,
                    "events": {
                        level: {"status": outcome["events"][level]["status"], "input": None}
                        for level in LEVELS
                    },
                    "source": {"run": source.relative_to(root).as_posix(), **link},
                }
                if cell.instance is not None:
                    metadata = {
                        "utilization": load / 100,
                        "deadline_tightness": tightness / 100,
                        "source_case_id": link["case_id"],
                        "source_instance_sha256": content_hash(cell.instance),
                    }
                    case = Case(
                        case_id=link["case_id"],
                        experiment="e1",
                        scale=cell.scale.lower(),
                        seed=cell.seed,
                        repeat=0,
                        factor="method",
                        factor_value="default",
                        severity="none",
                        slot_minutes=cell.instance.axis.slot_minutes,
                        instance=cell.instance,
                        base=None,
                        events=[],
                        context=None,
                        params=ReplanParams(seed=cell.seed, total_budget_s=10, num_workers=8),
                        metadata=metadata,
                    )
                    entry["initial"] = save(
                        f"inputs/{link['case_id']}/initial.json",
                        {
                            "case": case.model_dump(mode="json"),
                            "first_result": outcome["initial"]["result"],
                        },
                    )
                    if outcome["initial"]["status"] == "certified":
                        base = Plan.model_validate(outcome["initial"]["result"]["plan"])
                        for level in LEVELS:
                            event_row = outcome["events"][level]
                            if event_row["status"] == "ACCEPTED":
                                event = DeviceOutage.model_validate(event_row["event"])
                                event_case = case.model_copy(
                                    update={
                                        "case_id": f"{link['case_id']}-{level}",
                                        "experiment": "e2",
                                        "severity": level,
                                        "base": base,
                                    }
                                )
                                event_case = _post(event_case, event)
                                entry["events"][level]["input"] = save(
                                    f"inputs/{link['case_id']}/{level}.json",
                                    event_case.model_dump(mode="json"),
                                )
                entries.append(entry)
        if len(entries) != 54 or len({e["case_id"] for e in entries}) != 54:
            raise ValueError("unexpected cohort identities")
        save("inputs/index.json", {"schema_version": 1, "cells": entries})
        run.finish("completed", outputs=outputs)
    except BaseException:
        run.finish("failed", outputs=outputs)
        raise
    return run.dir


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("s0-cases-run", "s1-coverage-run", "s2-coverage-run", "config"):
        parser.add_argument(f"--{arg}", type=Path, required=True)
    args = parser.parse_args()
    print(
        export(
            Path("artifacts"),
            args.s0_cases_run,
            args.s1_coverage_run,
            args.s2_coverage_run,
            args.config,
        )
    )


if __name__ == "__main__":
    main()
