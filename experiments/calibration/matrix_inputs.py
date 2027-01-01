"""Freeze audited matrix inputs without carrying construction or recovery witnesses."""

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import yaml
from experiments.calibration.matrix_registry import LEVELS, registry
from experiments.calibration.matrix_source_session import _capture
from experiments.cases import _post
from experiments.contracts import Case
from scheduler_core.io.artifacts import ArtifactStore, Run
from scheduler_core.io.paths import inside, relative_path
from scheduler_core.models import DeviceOutage, Instance, Plan, ReplanParams


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def source_paths_in_store(root: Path, source_config: dict[str, Any]) -> list[Path]:
    """Allow nested source archives, but require every run to stay in its declared tree."""
    source_root = Path(source_config["root"]).absolute()
    source_root.relative_to(root)
    inside(root, source_root)
    paths = [Path(source_config[k]).absolute() for k in ("s0_cases", "s0_certified", "s1", "s2")]
    if len(set(paths)) != 4:
        raise ValueError("duplicate source binding")
    for path in paths:
        path.relative_to(source_root)
        relative_path(path.relative_to(root).as_posix(), reserved=False)
        inside(source_root, path)
    return paths


def export(store: ArtifactStore, sources: Path, shards: list[Path]) -> Path:
    """Audit archives, freeze physical inputs, and retain all registered gaps."""
    from experiments.calibration.matrix_audit_inputs import (
        audited_matrix_inputs,
        audited_reconstructed,
    )

    sources = sources.absolute()
    raw_sources = sources.read_bytes()
    source_config = yaml.safe_load(raw_sources)
    root = store.root
    shards = [p.absolute() for p in shards]
    source_paths = source_paths_in_store(root, source_config) + shards
    if len(set(source_paths)) != len(source_paths):
        raise ValueError("duplicate source binding")
    for path in source_paths:
        relative_path(path.relative_to(root).as_posix(), reserved=False)
        inside(root, path)

    def inventory() -> dict[Path, dict[str, str]]:
        return {p: {name: sha(raw) for name, raw in _capture(p).items()} for p in source_paths}

    initial_files = inventory()

    def verify_sources() -> None:
        if sources.read_bytes() != raw_sources or inventory() != initial_files:
            raise ValueError("source config or archive changed during audit")

    observations = (
        audited_matrix_inputs(sources, root, shards) if shards else audited_reconstructed(sources)
    )
    verify_sources()
    by_id = {item["case_id"]: item for item in observations}
    if len(by_id) != len(observations):
        raise ValueError("overlapping audited sources; select one source per coordinate")
    registered = registry()
    if set(by_id) != {item["case_id"] for item in registered}:
        raise ValueError("audited sources do not cover the complete matrix")
    for observation in observations:
        if observation["initial_status"] == "PENDING" or set(observation["events"]) != set(LEVELS):
            raise ValueError("audited matrix contains pending or missing coverage")
        if any(observation["events"][level]["status"] == "PENDING" for level in LEVELS):
            raise ValueError("audited matrix contains pending or missing coverage")
    bindings = [
        {
            "run": p.relative_to(root).as_posix(),
            "manifest_sha256": initial_files[p]["manifest.json"],
        }
        for p in source_paths
    ]
    payloads: dict[str, Any] = {}

    def save(name: str, value: Any) -> dict[str, str]:
        payloads[name] = value
        data = (json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + "\n").encode(
            "utf-8"
        )
        return {"path": name, "sha256": sha(data)}

    try:
        cells = []
        for coordinate in registered:
            cid = coordinate["case_id"]
            item = by_id.get(cid)
            entry = {
                **coordinate,
                "initial_status": "PENDING",
                "initial": None,
                "events": {level: {"status": "PENDING", "input": None} for level in LEVELS},
            }
            if item is not None:
                entry["initial_status"] = item["initial_status"]
                entry["events"] = {
                    level: {"status": item["events"][level]["status"], "input": None}
                    for level in LEVELS
                }
                if item["instance"] is not None:
                    instance = Instance.model_validate(item["instance"])
                    if instance.now != item["initial_now"]:
                        raise ValueError("initial clock mismatch")
                    case = Case(
                        case_id=cid,
                        experiment="e1",
                        scale=coordinate["scale"].lower(),
                        seed=coordinate["seed"],
                        repeat=0,
                        factor="method",
                        factor_value="default",
                        severity="none",
                        slot_minutes=instance.axis.slot_minutes,
                        instance=instance,
                        base=None,
                        events=[],
                        context=None,
                        params=ReplanParams(
                            seed=coordinate["seed"], total_budget_s=10, num_workers=8
                        ),
                        metadata={
                            "source_case_id": cid,
                            "utilization": coordinate["load"] / 100,
                            "deadline_tightness": coordinate["tightness"] / 100,
                        },
                    )
                    entry["initial"] = save(
                        f"inputs/{cid}/initial.json", case.model_dump(mode="json")
                    )
                    for level in LEVELS:
                        event_row = item["events"][level]
                        if event_row["event"] is None:
                            continue
                        if (
                            event_row["status"] not in ("certified", "ACCEPTED")
                            or item["initial_status"] != "certified"
                            or item["baseline"] is None
                        ):
                            raise ValueError("event lacks independent recovery certification")
                        baseline = Plan.model_validate(item["baseline"])
                        event_case = case.model_copy(
                            deep=True,
                            update={
                                "case_id": f"{cid}-{level}",
                                "experiment": "e2",
                                "severity": level,
                                "base": baseline,
                            },
                        )
                        event_case = _post(
                            event_case, DeviceOutage.model_validate(event_row["event"])
                        )
                        if (
                            event_case.context is None
                            or event_case.context.snapshot is None
                            or event_case.context.snapshot.as_of != event_row["now"]
                        ):
                            raise ValueError("event clock mismatch")
                        entry["events"][level]["input"] = save(
                            f"inputs/{cid}/{level}.json", event_case.model_dump(mode="json")
                        )
                elif item["initial_status"] == "certified" or any(
                    item["events"][level]["event"] is not None for level in LEVELS
                ):
                    raise ValueError("certified initial or event without instance")
            cells.append(entry)
        index_link = save(
            "inputs/index.json", {"schema_version": 1, "sources": bindings, "cells": cells}
        )
    except BaseException:
        raise
    run = store.new_run(
        "experiment",
        "matrix-method-inputs",
        "freeze",
        config=raw_sources,
        seeds=list(range(30)),
        inputs=[item["run"] for item in bindings],
        metadata={
            "source_config_sha256": sha(raw_sources),
            "input_index_sha256": index_link["sha256"],
        },
    )
    outputs: list[str] = []
    try:
        for name, value in payloads.items():
            run.write_json(name, value)
            outputs.append(name)
        verify_sources()
        run.finish("completed", outputs=outputs)
    except BaseException:
        run.finish("failed", outputs=outputs)
        raise
    return run.dir


def read_link(run: Run, link: dict[str, str]) -> bytes:
    """Read a registered file after checking its frozen hash and path."""
    if set(link) != {"path", "sha256"} or link["path"] not in run.manifest.outputs:
        raise ValueError("unregistered input")
    path = run.dir / relative_path(link["path"])
    inside(run.dir, path)
    data = path.read_bytes()
    if sha(data) != link["sha256"]:
        raise ValueError("input hash mismatch")
    return data


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--coverage-run", type=Path, action="append", default=[])
    parser.add_argument("--root", type=Path, default=Path("artifacts"))
    args = parser.parse_args()
    print(export(ArtifactStore(args.root), args.sources, args.coverage_run))


if __name__ == "__main__":
    main()
