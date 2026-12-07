"""Build the S2 cohort and certify actual initial and recovery plans."""

import argparse
import sys
from datetime import timedelta
from pathlib import Path
from typing import Any

from experiments.calibration.s0_certify import certify_baseline
from experiments.calibration.s1_records import S1Cell, sha256_file
from experiments.calibration.s2_cells import make_cell
from experiments.calibration.s2_classify import LEVELS, replay_event, unavailable_events
from experiments.calibration.s2_config import parse_config, preregistered
from experiments.calibration.s2_records import load_sources
from scheduler_core.io.artifacts import ArtifactStore
from scheduler_core.models import Plan


def build(
    s0: Path, s1: Path, config_path: Path, *, dry_run: bool = False, root: Path = Path("artifacts")
) -> Path | None:
    """Freeze all inputs before running any initial solver."""
    root, s0, s1 = root.absolute(), s0.absolute(), s1.absolute()
    raw = config_path.read_bytes()
    config = parse_config(raw)
    first, second, provenance = load_sources(root, s0, s1)
    if dry_run:
        print(f"{len(preregistered())} preregistered cells")
        return None
    run = ArtifactStore(root).new_run(
        "experiment",
        "p8-calibration-s2-coverage",
        "build",
        command=" ".join(sys.argv),
        config=raw,
        seeds=config["seeds"],
        inputs=[s0.relative_to(root).as_posix(), s1.relative_to(root).as_posix()],
        metadata=provenance["metadata"],
    )
    deadline = run.manifest.started_at + timedelta(minutes=config["max_wall_minutes"])
    outputs = []

    def save(path: str, value: Any) -> dict[str, str]:
        saved = run.write_json(path, value)
        outputs.append(path)
        return {"path": path, "sha256": sha256_file(saved)}

    try:
        cells = [
            make_cell(
                (first if load == 60 else second)[(scale, seed)],
                load,
                tightness,
                provenance["hashes"][(load, scale, seed)],
            )
            for load, tightness, scale, seed in preregistered()
        ]
        links = [
            {"case_id": c["case_id"], "cell": save(f"coverage/cells/{c['case_id']}.json", c)}
            for c in cells
        ]
        rows: list[dict[str, Any]] = []
        partial = False
        for record, link in zip(cells, links, strict=True):
            cell = S1Cell.model_validate(record["cell"])
            assert (
                cell.instance is not None
                and cell.reference is not None
                and cell.alternate is not None
            )
            initial = certify_baseline(
                cell.instance, [cell.reference, cell.alternate], cell.seed, deadline
            )
            if initial["status"] in (
                "INVALID_BASELINE",
                "INFEASIBLE_WITNESS_CONFLICT",
                "INFEASIBLE",
            ):
                raise ValueError(f"baseline contradicts valid reference: {cell.case_id}")
            if initial["status"] == "certified":
                base = Plan.model_validate(initial["result"]["plan"])
                events = {
                    level: replay_event(cell, base, level, config["candidate_limit"], deadline)
                    for level in LEVELS
                }
            else:
                events = unavailable_events("INIT_UNRESOLVED")
            partial |= initial["status"] == "BUDGET_EXHAUSTED" or any(
                e["status"] == "BUDGET_EXHAUSTED" for e in events.values()
            )
            outcome = {"case_id": cell.case_id, "initial": initial, "events": events}
            link["outcome"] = save(f"coverage/outcomes/{cell.case_id}.json", outcome)
            rows.extend(
                {
                    "case_id": cell.case_id,
                    "load": record["load"],
                    "tightness": record["tightness"],
                    "scale": cell.scale,
                    "seed": cell.seed,
                    "severity": level,
                    **events[level],
                }
                for level in LEVELS
            )
        save("coverage/index.json", {"schema_version": 1, "cells": links})
        save("coverage/rows.json", rows)
        run.finish("partial" if partial else "completed", outputs=outputs)
    except Exception as error:
        try:
            save(
                "coverage/failure.json", {"error_type": type(error).__name__, "message": str(error)}
            )
            run.finish("failed", outputs=outputs)
        except Exception as finish_error:
            error.add_note(f"Could not finalize failed run: {finish_error}")
        raise
    return run.dir


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--s0-cases-run", type=Path, required=True)
    parser.add_argument("--s1-coverage-run", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    result = build(args.s0_cases_run, args.s1_coverage_run, args.config, dry_run=args.dry_run)
    if result is not None:
        print(result)


if __name__ == "__main__":
    main()
