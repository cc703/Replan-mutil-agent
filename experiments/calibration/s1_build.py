"""Build and certify preregistered S1 coverage using the explicit S0 cohort."""

import argparse
import sys
from datetime import timedelta
from pathlib import Path
from typing import Any

from experiments.calibration.s0_certify import certify_baseline
from experiments.calibration.s1_cells import build_cell
from experiments.calibration.s1_classify import LEVELS, replay_event, unavailable_events
from experiments.calibration.s1_config import parse_config, preregistered
from experiments.calibration.s1_records import load_donors, sha256_file
from scheduler_core.io.artifacts import ArtifactStore
from scheduler_core.models import Plan


def build(
    s0_cases_run: Path, config_path: Path, *, dry_run: bool = False, root: Path = Path("artifacts")
) -> Path | None:
    """Freeze all construction cells, then run one baseline and event replay per cell."""
    root = root.absolute()
    raw = config_path.read_bytes()
    config = parse_config(raw)
    donors = load_donors(root, s0_cases_run.absolute())
    if dry_run:
        print(f"{len(preregistered(config))} preregistered cells")
        return None
    run = ArtifactStore(root).new_run(
        "experiment",
        "p8-calibration-s1-coverage",
        "build",
        command=" ".join(sys.argv),
        config=raw,
        seeds=config.seeds,
        inputs=[donors.run.dir.relative_to(root).as_posix()],
        metadata={
            "s0_manifest_sha256": donors.manifest_sha256,
            "s0_index_sha256": donors.index_sha256,
        },
    )
    deadline = run.manifest.started_at + timedelta(minutes=config.max_wall_minutes)
    outputs: list[str] = []

    def save(path: str, value: Any) -> dict[str, str]:
        saved = run.write_json(path, value)
        outputs.append(path)
        return {"path": path, "sha256": sha256_file(saved)}

    try:
        cells = [
            build_cell(donors.records[(scale, seed)], target, config)
            for scale, seed, target in preregistered(config)
        ]
        links = [
            {
                "case_id": c.case_id,
                "cell": save(f"coverage/cells/{c.case_id}.json", c.model_dump(mode="json")),
            }
            for c in cells
        ]
        rows: list[dict[str, Any]] = []
        partial = False
        for cell, link in zip(cells, links, strict=True):
            initial: dict[str, Any]
            if cell.status != "CONSTRUCTED":
                initial = {"status": cell.status, "result": None, "validation": None}
                events = unavailable_events(
                    "NOT_APPLICABLE_INIT"
                    if cell.status == "INIT_PROVEN_INFEASIBLE"
                    else "INIT_NOT_CONSTRUCTED"
                )
            else:
                assert (
                    cell.instance is not None
                    and cell.reference is not None
                    and cell.alternate is not None
                )
                initial = certify_baseline(
                    cell.instance, [cell.reference, cell.alternate], cell.seed, deadline
                )
                if initial["status"] in ("INVALID_BASELINE", "INFEASIBLE_WITNESS_CONFLICT"):
                    raise ValueError(f"baseline contradicts construction: {cell.case_id}")
                if initial["status"] == "certified":
                    base = Plan.model_validate(initial["result"]["plan"])
                    events = {
                        level: replay_event(cell, base, level, config.candidate_limit, deadline)
                        for level in LEVELS
                    }
                else:
                    events = unavailable_events(
                        "BUDGET_EXHAUSTED"
                        if initial["status"] == "BUDGET_EXHAUSTED"
                        else "NOT_APPLICABLE_INIT"
                    )
            partial |= initial["status"] == "BUDGET_EXHAUSTED" or any(
                e["status"] == "BUDGET_EXHAUSTED" for e in events.values()
            )
            outcome = {"case_id": cell.case_id, "initial": initial, "events": events}
            link["outcome"] = save(f"coverage/outcomes/{cell.case_id}.json", outcome)
            rows.extend(
                {
                    "case_id": cell.case_id,
                    "scale": cell.scale,
                    "seed": cell.seed,
                    "target": cell.target,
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
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    result = build(args.s0_cases_run, args.config, dry_run=args.dry_run)
    if result is not None:
        print(result)


if __name__ == "__main__":
    main()
