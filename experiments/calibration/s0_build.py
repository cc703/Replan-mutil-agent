"""Build a preregistered S0 calibration ArtifactStore run."""

import argparse
import hashlib
import sys
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from experiments.calibration.construct import reconstruct
from experiments.calibration.flow import resource_certificates
from experiments.calibration.occupancy import (
    open_device_capacity,
    plan_device_occupancy,
    processing_work,
)
from experiments.calibration.propagation import earliest_completion
from experiments.calibration.s0_config import FAMILY, case_id, parse_config, preregistered
from experiments.calibration.s0_construct import build_s0_case
from experiments.calibration.s0_schema import S0CaseRecord
from scheduler_core.generate import generate_instance
from scheduler_core.io.artifacts import ArtifactStore
from scheduler_core.validate import validate
from simulator.log import content_hash


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _diagnostic(scale: str) -> dict[str, Any]:
    source = generate_instance(scale, 0.6, 0.25, 0)
    historical, reference, _ = reconstruct(scale)
    original_tasks = {t.id: t for t in source.tasks}
    setup = historical.model_copy(update={"setups": source.setups})
    calendar = setup.model_copy(update={"blocked": source.blocked})
    restored = calendar.model_copy(
        update={
            "persons": source.persons,
            "tasks": [
                t.model_copy(
                    update={
                        "required_skills": original_tasks[t.id].required_skills,
                        "requires_person": original_tasks[t.id].requires_person,
                    }
                )
                for t in historical.tasks
            ],
        }
    )
    results = []
    for label, instance in (("setup", setup), ("calendar", calendar), ("personnel", restored)):
        work = processing_work(instance)
        occupancy = plan_device_occupancy(instance, reference)
        capacity = sum(open_device_capacity(instance).values())
        results.append(
            {
                "stage": label,
                "instance": instance.model_dump(mode="json"),
                "validation": validate(instance, reference).model_dump(mode="json"),
                "W_proc": work,
                "W_occ": occupancy,
                "C_net": capacity,
                "certificates": [asdict(c) for c in resource_certificates(instance)],
                "propagation": asdict(earliest_completion(instance)),
            }
        )
    return {"scale": scale, "reference": reference.model_dump(mode="json"), "stages": results}


def build(
    config_path: Path, *, dry_run: bool = False, root: Path = Path("artifacts")
) -> Path | None:
    """Create a complete indexed run, preserving all preregistered cells."""
    raw = config_path.read_bytes()
    config = parse_config(raw)
    cells = preregistered(config)
    if dry_run:
        print(f"{len(cells)} preregistered cells")
        return None
    run = ArtifactStore(root).new_run(
        "experiment",
        "p8-calibration-s0",
        "build",
        command=" ".join(sys.argv),
        config=raw,
        seeds=config.seeds,
    )
    deadline = run.manifest.started_at + timedelta(minutes=config.max_wall_minutes)
    outputs: list[str] = []
    sources: dict[tuple[str, int], dict[str, str]] = {}
    for scale_name in config.scales:
        for seed in config.seeds:
            instance = generate_instance(scale_name, 0.6, 0.25, seed)
            name = f"sources/{scale_name.lower()}-{seed}.json"
            path = run.write_json(name, instance.model_dump(mode="json"))
            outputs.append(name)
            sources[(scale_name, seed)] = {
                "path": name,
                "sha256": _digest(path),
                "semantic_sha256": content_hash(instance),
            }
    links = []
    partial = False
    for gradient, scale, seed in cells:
        if datetime.now(timezone.utc) >= deadline:
            partial = True
            record = S0CaseRecord(
                case_id=case_id(scale, seed, gradient),
                family=FAMILY,
                gradient=gradient,
                scale=scale,
                seed=seed,
                status="UNRESOLVED",
                reason="BUDGET_EXHAUSTED",
                source_instance_sha256=sources[(scale, seed)]["semantic_sha256"],
            )
        else:
            record = build_s0_case(scale, seed, gradient, config)
        record.provenance["source"] = sources[(scale, seed)]
        name = f"cases/{record.case_id}.json"
        path = run.write_json(name, record.model_dump(mode="json"))
        outputs.append(name)
        links.append(
            {
                "case_id": record.case_id,
                "status": record.status,
                "path": name,
                "sha256": _digest(path),
            }
        )
    diagnostics = []
    for scale_name in config.scales:
        if datetime.now(timezone.utc) >= deadline:
            partial = True
            diagnostics.append({"scale": scale_name, "status": "BUDGET_EXHAUSTED"})
            continue
        name = f"diagnostics/{scale_name.lower()}.json"
        path = run.write_json(name, _diagnostic(scale_name))
        outputs.append(name)
        diagnostics.append(
            {"scale": scale_name, "status": "completed", "path": name, "sha256": _digest(path)}
        )
    run.write_json(
        "cases/index.json", {"schema_version": 1, "cases": links, "diagnostics": diagnostics}
    )
    outputs.append("cases/index.json")
    run.finish("partial" if partial else "completed", outputs=outputs)
    return run.dir


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    path = build(args.config, dry_run=args.dry_run)
    if path is not None:
        print(path)


if __name__ == "__main__":
    main()
