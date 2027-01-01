"""Build one preregistered controlled-overlay continuation shard."""

import argparse
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from collections.abc import Callable

from experiments.calibration.matrix_config import load_config, parse_config
from experiments.calibration.matrix_registry import LEVELS, registry, select
from experiments.calibration.matrix_records import load_sources
from experiments.calibration.matrix_cells import base_cell, derive, make_donor
from experiments.calibration.matrix_events import certify
from experiments.calibration.s0_certify import certify_baseline
from experiments.calibration.s1_classify import unavailable_events
from experiments.calibration.s1_records import S1Cell, read_evidence, sha256_file
from scheduler_core.io.artifacts import ArtifactStore, Run
from scheduler_core.models import Plan


def build(
    config_path: Path,
    sources_path: Path,
    *,
    dry_run: bool = False,
    root: Path = Path("artifacts"),
    resume_run: Path | None = None,
) -> Path | None:
    """Audit four sources, freeze the whole registry and construct a registered shard."""
    data = config_path.read_bytes()
    if parse_config(data)["batch"] == "C3":
        from experiments.calibration.matrix_source_session import _SourceSession

        session = _SourceSession(sources_path)
        return _build(
            config_path,
            sources_path,
            dry_run=dry_run,
            root=root,
            resume_run=resume_run,
            session=session,
            config_bytes=data,
        )
    return _build(config_path, sources_path, dry_run=dry_run, root=root, resume_run=resume_run)


def _build(
    config_path: Path,
    sources_path: Path,
    *,
    dry_run: bool = False,
    root: Path = Path("artifacts"),
    resume_run: Path | None = None,
    session: Any = None,
    config_bytes: bytes | None = None,
    on_start: Callable[[Path], None] | None = None,
) -> Path | None:
    config = load_config(config_path) if config_bytes is None else parse_config(config_bytes)
    paths, hashes = (
        load_sources(sources_path) if session is None else (session.paths, session.hashes)
    )
    chosen = select(config["batch"], config["scale"], config["first_seed"])
    prior = None
    if resume_run is not None:
        from experiments.calibration.matrix_build_resume import _load_resume

        prior = _load_resume(root, resume_run, config_path, paths, hashes, session)
    if dry_run:
        if session is not None:
            session.finish()
        print(
            f"810 registered cells, 2430 event placeholders; {config['batch']} shard: {len(chosen)} cells; four sources audited"
        )
        return None
    root = root.absolute()
    run = ArtifactStore(root).new_run(
        "experiment",
        "matrix-calibration",
        "build",
        command=" ".join(sys.argv),
        config=config_path.read_bytes() if config_bytes is None else config_bytes,
        seeds=sorted({r["seed"] for r in chosen}),
        inputs=[],
        metadata={
            **{f"source_{k}_path": str(v) for k, v in paths.items()},
            **{f"source_{k}_manifest_sha256": v for k, v in hashes.items()},
            "sources_file_sha256": sha256_file(sources_path),
            **(prior.metadata if prior else {}),
        },
    )
    if on_start is not None:
        on_start(run.dir)
    deadline = run.manifest.started_at + timedelta(minutes=config["max_wall_minutes"])
    outputs: list[str] = []

    def save(path: str, value: Any) -> dict[str, str]:
        target = run.write_json(path, value)
        outputs.append(path)
        return {"path": path, "sha256": sha256_file(target)}

    try:
        all_rows = registry()
        if session is None:
            s0idx = read_evidence(Run(paths["root"], paths["s0_certified"]), "certified/index.json")
            s1idx = read_evidence(Run(paths["root"], paths["s1"]), "coverage/index.json")
            s2idx = read_evidence(Run(paths["root"], paths["s2"]), "coverage/index.json")
        else:
            indexes = session.indexes()
            s0idx, s1idx, s2idx = (indexes[key] for key in ("s0_certified", "s1", "s2"))
        map0 = {(e["scale"], e["seed"]): e for e in s0idx["cases"] if e["gradient"] == "R3"}
        map1 = {e["case_id"]: e for e in s1idx["cells"]}
        map2 = {e["case_id"]: e for e in s2idx["cells"]}
        for r in all_rows:
            if r["batch"] != "RECONSTRUCTED":
                continue
            sid = f"{r['scale'].lower()}-{r['seed']}-u{r['load']}"
            if r["load"] == 60 and r["tightness"] == 25:
                entry = map0[(r["scale"], r["seed"])]
                r["source"] = {"archive": "s0_certified", "entry": entry}
                r["status"] = entry["status"]
                r["events"] = {level: entry["events"][level]["status"] for level in LEVELS}
            elif r["tightness"] == 25:
                entry = map1[sid]
                r["source"] = {"archive": "s1", "entry": entry}
                outcome = (
                    session.read("s1", entry["outcome"]["path"], entry["outcome"]["sha256"])
                    if session is not None
                    else read_evidence(
                        Run(paths["root"], paths["s1"]),
                        entry["outcome"]["path"],
                        entry["outcome"]["sha256"],
                    )
                )
                r["status"] = outcome["initial"]["status"]
                r["events"] = {level: outcome["events"][level]["status"] for level in LEVELS}
            else:
                entry = map2[f"{sid}-t{r['tightness']}"]
                r["source"] = {"archive": "s2", "entry": entry}
                outcome = (
                    session.read("s2", entry["outcome"]["path"], entry["outcome"]["sha256"])
                    if session is not None
                    else read_evidence(
                        Run(paths["root"], paths["s2"]),
                        entry["outcome"]["path"],
                        entry["outcome"]["sha256"],
                    )
                )
                r["status"] = outcome["initial"]["status"]
                r["events"] = {level: outcome["events"][level]["status"] for level in LEVELS}
        save("coverage/registry.json", {"schema_version": 1, "cells": all_rows})
        if prior:
            save("coverage/resume.json", prior.provenance)
        old_s1 = Run(paths["root"], paths["s1"])
        donors: dict[tuple[str, int], Any] = {}
        donor_links: dict[tuple[str, int], dict[str, str]] = {}
        bases: dict[tuple[str, int, int], S1Cell | None] = {}
        links = []
        for item in chosen:
            cid = item["case_id"]
            old_record = prior.records[cid] if prior else None
            if old_record is not None and old_record["status"] != "BUDGET_EXHAUSTED":
                source = old_record.get("source_link")
                if source and source["archive"] == "this_run":
                    dk = (item["scale"], item["seed"])
                    if dk not in donor_links:
                        assert prior is not None
                        donor = prior.donors[dk]
                        donors[dk] = donor
                        donor_links[dk] = save(source["path"], donor.model_dump(mode="json"))
                        if donor_links[dk]["sha256"] != source["sha256"]:
                            raise ValueError("copied donor hash mismatch")
                links.append(
                    {"case_id": cid, "cell": save(f"coverage/cells/{cid}.json", old_record)}
                )
                continue
            construction_start = time.perf_counter()
            source_link = None
            now = datetime.now(timezone.utc)
            if now >= deadline:
                record = {
                    "case_id": cid,
                    "status": "BUDGET_EXHAUSTED",
                    "reason": "CONSTRUCTION_DEADLINE",
                }
            else:
                key = (item["scale"], item["seed"], item["load"])
                if key not in bases:
                    if item["seed"] < 3:
                        link = map1[f"{item['scale'].lower()}-{item['seed']}-u95"]["cell"]
                        bases[key] = S1Cell.model_validate(
                            read_evidence(old_s1, link["path"], link["sha256"])
                        )
                        source_link = {"archive": "s1", **link}
                    else:
                        dk = key[:2]
                        if dk not in donors:
                            donors[dk] = make_donor(*dk)
                            donor_links[dk] = save(
                                f"coverage/donors/{dk[0].lower()}-{dk[1]}.json",
                                donors[dk].model_dump(mode="json"),
                            )
                        bases[key] = base_cell(donors[dk], key[2])
                base = bases[key]
                if item["seed"] < 3:
                    source_link = {
                        "archive": "s1",
                        **map1[f"{item['scale'].lower()}-{item['seed']}-u95"]["cell"],
                    }
                else:
                    source_link = {"archive": "this_run", **donor_links[key[:2]]}
                record = (
                    derive(base, item["tightness"])
                    if base is not None
                    else {
                        "case_id": cid,
                        "status": "INIT_NOT_CONSTRUCTED",
                        "reason": "S0_DONOR_UNAVAILABLE",
                    }
                )
            record["source_link"] = source_link
            record["construction_wall_seconds"] = time.perf_counter() - construction_start
            links.append({"case_id": cid, "cell": save(f"coverage/cells/{cid}.json", record)})
        rows: list[dict[str, Any]] = []
        partial = False
        for item, link in zip(chosen, links, strict=True):
            cid = item["case_id"]
            import json

            record = json.loads((run.dir / link["cell"]["path"]).read_bytes())
            start = time.perf_counter()
            cpu_start = time.process_time()
            initial_seconds = 0.0
            event_seconds: dict[str, float] = {}
            solver_calls = 0
            old_outcome = prior.outcomes[cid] if prior else None
            if old_outcome and old_outcome["initial"]["status"] != "BUDGET_EXHAUSTED":
                initial = old_outcome["initial"]
                initial_seconds = old_outcome["initial_wall_seconds"]
                solver_calls = old_outcome["solver_calls"]
                events = dict(old_outcome["events"])
                event_seconds = dict(old_outcome["event_wall_seconds"])
                if initial["status"] == "certified":
                    cell = S1Cell.model_validate(record["cell"])
                    baseline = Plan.model_validate(initial["result"]["plan"])
                    for level in LEVELS:
                        if events[level]["status"] == "BUDGET_EXHAUSTED":
                            event_start = time.perf_counter()
                            events[level] = certify(cell, baseline, level, deadline)
                            event_seconds[level] += time.perf_counter() - event_start
            elif record["status"] != "CONSTRUCTED":
                initial = {"status": record["status"], "result": None, "validation": None}
                event_status = {
                    "BUDGET_EXHAUSTED": "BUDGET_EXHAUSTED",
                    "INIT_PROVEN_INFEASIBLE": "NOT_APPLICABLE_INIT_PROVEN_INFEASIBLE",
                }.get(record["status"], "INIT_NOT_CONSTRUCTED")
                events = unavailable_events(event_status)
            else:
                cell = S1Cell.model_validate(record["cell"])
                assert (
                    cell.instance is not None
                    and cell.reference is not None
                    and cell.alternate is not None
                )
                initial_start = time.perf_counter()
                initial = certify_baseline(
                    cell.instance, [cell.reference, cell.alternate], cell.seed, deadline
                )
                initial_seconds = time.perf_counter() - initial_start
                solver_calls = int(initial["status"] != "BUDGET_EXHAUSTED")
                if initial["status"] in (
                    "INVALID_BASELINE",
                    "INFEASIBLE_WITNESS_CONFLICT",
                    "INFEASIBLE",
                ):
                    raise ValueError(f"baseline contradicts valid reference: {cid}")
                if initial["status"] == "certified":
                    baseline = Plan.model_validate(initial["result"]["plan"])
                    events = {}
                    for level in LEVELS:
                        event_start = time.perf_counter()
                        events[level] = certify(cell, baseline, level, deadline)
                        event_seconds[level] = time.perf_counter() - event_start
                else:
                    events = unavailable_events(
                        "BUDGET_EXHAUSTED"
                        if initial["status"] == "BUDGET_EXHAUSTED"
                        else "INIT_UNRESOLVED"
                    )
            partial |= initial["status"] == "BUDGET_EXHAUSTED" or any(
                e["status"] == "BUDGET_EXHAUSTED" for e in events.values()
            )
            outcome = {
                "case_id": cid,
                "initial": initial,
                "events": events,
                "certification_wall_seconds": time.perf_counter() - start,
                "certification_cpu_seconds": time.process_time() - cpu_start,
                "initial_wall_seconds": initial_seconds,
                "event_wall_seconds": event_seconds,
                "solver_calls": solver_calls,
            }
            link["outcome"] = save(f"coverage/outcomes/{cid}.json", outcome)
            rows.extend({**item, "severity": level, "event": events[level]} for level in LEVELS)
        save("coverage/index.json", {"schema_version": 1, "cells": links})
        save("coverage/rows.json", rows)
        if session is not None:
            if resume_run is not None:
                session.finish()
            else:
                session.verify()
            if config_bytes != config_path.read_bytes():
                raise ValueError("config changed during build")
        run.finish("partial" if partial else "completed", outputs=outputs)
    except Exception as error:
        save("coverage/failure.json", {"error_type": type(error).__name__, "message": str(error)})
        run.finish("failed", outputs=outputs)
        raise
    return run.dir


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--sources", required=True, type=Path)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--resume-run", type=Path)
    args = parser.parse_args()
    path = build(args.config, args.sources, dry_run=args.dry_run, resume_run=args.resume_run)
    if path is not None:
        print(path)


if __name__ == "__main__":
    main()
