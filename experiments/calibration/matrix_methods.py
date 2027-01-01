"""Run fixed three-repeat offline matrix method shards against frozen inputs."""

import argparse
import copy
import json
import time
import threading
import os
from pathlib import Path
from typing import Any
from unittest.mock import patch

import yaml
from ortools.sat.python import cp_model
from experiments.calibration.matrix_inputs import read_link, sha
from experiments.calibration.matrix_registry import LEVELS, registry
from experiments.config import ExperimentConfig
from experiments.contracts import Case, MethodResult
from experiments.methods import execute_method
from experiments.metrics import measure
from experiments.repeats import expand_repeats
from scheduler_core.io.artifacts import ArtifactStore, Run
from scheduler_core.models import ReplanParams
from scheduler_core.validate import validate


def _working_set() -> int | None:
    """Read this process's current Windows working set, or None if unavailable."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
            (name, ctypes.c_size_t)
            for name in (
                "peak",
                "current",
                "quota_peak_paged",
                "quota_paged",
                "quota_peak_nonpaged",
                "quota_nonpaged",
                "pagefile",
                "peak_pagefile",
            )
        ]

    counters = Counters()
    counters.cb = ctypes.sizeof(counters)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    psapi.GetProcessMemoryInfo.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(Counters),
        wintypes.DWORD,
    ]
    psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
    if not psapi.GetProcessMemoryInfo(
        kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb
    ):
        return None
    return int(counters.current)


class _MemorySampler:
    """Sample total process working set; this is a lower bound on the true peak."""

    def __init__(self) -> None:
        self.peak: int | None = None
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self._sample, daemon=True)

    def _sample(self) -> None:
        while True:
            current = _working_set()
            if current is not None:
                self.peak = max(self.peak or 0, current)
            if self.stop_event.wait(0.02):
                break

    def start(self) -> None:
        self.thread.start()

    def stop(self) -> None:
        self.stop_event.set()
        self.thread.join()
        current = _working_set()
        if current is not None:
            self.peak = max(self.peak or 0, current)


def parse_config(raw: bytes) -> dict[str, Any]:
    """Validate a fixed seed/scale shard and the approved experiment settings."""
    config = yaml.safe_load(raw)
    if not isinstance(config, dict) or set(config) != {
        "schema_version",
        "scales",
        "seeds",
        "repeats",
        "solver_seconds",
        "workers",
        "max_wall_minutes",
        "methods",
    }:
        raise ValueError("invalid methods configuration keys")
    scales, seeds = config["scales"], config["seeds"]
    if not isinstance(scales, list) or scales not in (["S", "M", "L"], ["S"], ["M"], ["L"]):
        raise ValueError("invalid fixed scale shard")
    if not isinstance(seeds, list) or any(type(seed) is not int for seed in seeds):
        raise ValueError("invalid seed shard")
    allowed = [[0, 1, 2], [4, 5]] + [list(range(n, n + 3)) for n in range(6, 30, 3)]
    if not (
        (scales == ["S", "M", "L"] and seeds == [3]) or (len(scales) == 1 and seeds in allowed)
    ):
        raise ValueError("invalid or overlapping preregistered shard")
    expected = {
        "schema_version": 1,
        "repeats": 3,
        "solver_seconds": 10,
        "workers": 8,
        "max_wall_minutes": 180,
        "methods": {"e1": ["cp_sat", "edd"], "e2": ["b2", "b3", "m"]},
    }
    if any(config[key] != value for key, value in expected.items()):
        raise ValueError("methods configuration differs from registration")
    return config


def jobs_for(
    source: Run, config: dict[str, Any]
) -> tuple[dict[str, Any], list[tuple[str, Case, str]]]:
    """Check the frozen registry and return every eligible method attempt."""
    manifest = source.manifest
    if manifest.name != "matrix-method-inputs" or manifest.status != "completed":
        raise ValueError("expected a completed matrix input freeze")
    if (
        "inputs/index.json" not in manifest.outputs
        or sha((source.dir / "config.yaml").read_bytes()) != manifest.config_sha256
    ):
        raise ValueError("unregistered index or config mismatch")
    index_bytes = (source.dir / "inputs/index.json").read_bytes()
    if sha(index_bytes) != manifest.metadata.get("input_index_sha256"):
        raise ValueError("input index hash mismatch")
    index = json.loads(index_bytes)
    if set(index) != {"schema_version", "sources", "cells"} or index["schema_version"] != 1:
        raise ValueError("invalid frozen index")
    cells, expected = index["cells"], registry()
    if len(cells) != len(expected):
        raise ValueError("invalid registry size")
    jobs: list[tuple[str, Case, str]] = []
    for cell, coord in zip(cells, expected, strict=True):
        if any(
            cell[k] != coord[k]
            for k in ("case_id", "scale", "seed", "load", "tightness", "batch", "status")
        ) or set(cell["events"]) != set(LEVELS):
            raise ValueError("invalid registry coordinate")
        selected = cell["scale"] in config["scales"] and cell["seed"] in config["seeds"]
        if cell["initial_status"] == "PENDING" or any(
            cell["events"][level]["status"] == "PENDING" for level in LEVELS
        ):
            raise ValueError("frozen matrix is not fully covered by audited sources")
        initial = cell["initial"]
        if initial is None and cell["initial_status"] == "certified":
            raise ValueError("certified initial lacks instance")
        if initial is None:
            if any(cell["events"][level]["input"] is not None for level in LEVELS):
                raise ValueError("event without initial")
            continue
        case = Case.model_validate_json(read_link(source, initial))
        if (
            case.case_id,
            case.experiment,
            case.seed,
            case.scale,
            case.repeat,
            case.base,
            case.events,
            case.context,
        ) != (coord["case_id"], "e1", coord["seed"], coord["scale"].lower(), 0, None, [], None):
            raise ValueError("invalid E1 input")
        if case.params != ReplanParams(
            seed=coord["seed"], total_budget_s=10, num_workers=8
        ) or case.metadata != {
            "source_case_id": coord["case_id"],
            "utilization": coord["load"] / 100,
            "deadline_tightness": coord["tightness"] / 100,
        }:
            raise ValueError("invalid E1 parameters")
        if selected:
            for repeated in expand_repeats(case, 3):
                jobs.extend(
                    (coord["case_id"], repeated, method) for method in config["methods"]["e1"]
                )
        for level in LEVELS:
            event = cell["events"][level]
            if event["input"] is not None and cell["initial_status"] != "certified":
                raise ValueError("event without certified baseline")
            if (event["input"] is not None) != (event["status"] in ("certified", "ACCEPTED")):
                raise ValueError("event eligibility mismatch")
            if event["input"] is None:
                continue
            other = Case.model_validate_json(read_link(source, event["input"]))
            if (
                other.case_id != f"{coord['case_id']}-{level}"
                or other.experiment != "e2"
                or other.seed != case.seed
                or other.repeat != 0
                or other.severity != level
                or other.base is None
                or len(other.events) != 1
                or other.context is None
                or other.params != case.params
                or other.metadata != case.metadata
            ):
                raise ValueError("invalid E2 input")
            if selected:
                for repeated in expand_repeats(other, 3):
                    jobs.extend(
                        (coord["case_id"], repeated, method) for method in config["methods"]["e2"]
                    )
    return index, jobs


def _same_resume_case(saved: Any, expected: dict[str, Any]) -> bool:
    """Compare JSON strictly, allowing only the three instance set orders to differ."""

    def normalize(value: Any) -> str:
        value = copy.deepcopy(value)
        instance = value["instance"]
        for collection, field in (
            ("persons", "skills"),
            ("devices", "capabilities"),
            ("tasks", "required_skills"),
        ):
            items = instance[collection]
            if not isinstance(items, list):
                raise ValueError("invalid instance collection")
            for item in items:
                members = item[field]
                if (
                    not isinstance(members, list)
                    or any(type(member) is not str for member in members)
                    or len(set(members)) != len(members)
                ):
                    raise ValueError("invalid set serialization")
                item[field] = sorted(members)
        return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)

    try:
        return normalize(saved) == normalize(expected)
    except (KeyError, TypeError, ValueError):
        return False


def run_methods(
    store: ArtifactStore, inputs: Path, config_path: Path, resume_path: Path | None = None
) -> Path:
    """Execute or explicitly leave pending each preregistered attempt."""
    raw = config_path.read_bytes()
    config = parse_config(raw)
    source = Run(store.root, inputs.absolute())
    index, jobs = jobs_for(source, config)
    input_index_hash = sha((source.dir / "inputs/index.json").read_bytes())
    metadata = {
        "input_index_sha256": input_index_hash,
        "input_manifest_sha256": sha((source.dir / "manifest.json").read_bytes()),
    }
    prior_rows: list[dict[str, Any]] = []
    prior_payloads: dict[str, Any] = {}
    pending_ids = {(sid, case.case_id, case.repeat, method): case for sid, case, method in jobs}
    run_inputs = [source.dir.relative_to(store.root).as_posix()]
    if resume_path is not None:
        prior = Run(store.root, resume_path.absolute())
        manifest = prior.manifest
        if manifest.name != "matrix-methods" or manifest.status != "partial":
            raise ValueError("resume requires a partial methods run")
        if (prior.dir / "config.yaml").read_bytes() != raw or any(
            manifest.metadata.get(k) != v for k, v in metadata.items()
        ):
            raise ValueError("resume configuration or input mismatch")
        index_path = prior.dir / "methods/index.json"
        if "methods/index.json" not in manifest.outputs:
            raise ValueError("resume index is not registered")
        prior_bytes = index_path.read_bytes()
        prior_index = json.loads(prior_bytes)
        if (
            set(prior_index) != {"schema_version", "rows", "pending"}
            or prior_index["schema_version"] != 1
        ):
            raise ValueError("invalid resume index")
        seen: set[tuple[str, str, int, str]] = set()
        for row in prior_index["rows"]:
            key = (row["source_case_id"], row["case_id"], row["repeat"], row["method"])
            if key in seen or key not in pending_ids:
                raise ValueError("duplicate or unregistered resume attempt")
            seen.add(key)
            name = row["path"]
            if name != f"methods/rows/{key[1]}-r{key[2]}-{key[3]}.json":
                raise ValueError("invalid resume row path")
            payload = json.loads(read_link(prior, {"path": name, "sha256": row["sha256"]}))
            if (
                not _same_resume_case(payload["case"], pending_ids[key].model_dump(mode="json"))
                or payload["row"]["method"] != key[3]
                or payload["result"]["status"] != row["status"]
                or payload["cost"] != row["cost"]
                or payload["row"]["input_sha256"] != row["input_sha256"]
                or payload["row"]["event_sha256"] != row["event_sha256"]
            ):
                raise ValueError("resume row does not match registered attempt")
            prior_case = pending_ids[key]
            prior_result = MethodResult.model_validate(payload["result"])
            if measure(prior_case, key[3], prior_result).model_dump(mode="json") != payload["row"]:
                raise ValueError("resume measurement mismatch")
            checked = (
                validate(
                    prior_case.instance,
                    prior_result.plan,
                    base=prior_case.base,
                    context=prior_case.context,
                ).model_dump(mode="json")
                if prior_result.plan
                else None
            )
            if checked != payload["validation"]:
                raise ValueError("resume validation mismatch")
            prior_payloads[name] = payload
            prior_rows.append(row)
        for pending in prior_index["pending"]:
            key = (
                pending["source_case_id"],
                pending["case_id"],
                pending["repeat"],
                pending["method"],
            )
            if key in seen or key not in pending_ids:
                raise ValueError("duplicate or unregistered pending attempt")
            seen.add(key)
        if seen != set(pending_ids):
            raise ValueError("resume attempt registry incomplete")
        completed = {
            (r["source_case_id"], r["case_id"], r["repeat"], r["method"]) for r in prior_rows
        }
        jobs = [
            job for job in jobs if (job[0], job[1].case_id, job[1].repeat, job[2]) not in completed
        ]
        metadata.update(
            {
                "resume_manifest_sha256": sha((prior.dir / "manifest.json").read_bytes()),
                "resume_index_sha256": sha(prior_bytes),
            }
        )
        run_inputs.append(prior.dir.relative_to(store.root).as_posix())
    run = store.new_run(
        "experiment",
        "matrix-methods",
        "methods",
        config=raw,
        seeds=config["seeds"],
        inputs=run_inputs,
        metadata=metadata,
    )
    experiment_config = ExperimentConfig(
        name="matrix_methods",
        mode="smoke",
        experiments=["e1", "e2"],
        scales=["s", "m", "l"],
        utilizations=[0.6, 0.8, 0.95],
        deadline_tightness=[0.25, 0.5, 0.75],
        severities=["light", "medium", "heavy"],
        seeds=config["seeds"],
        repeats=3,
        methods=config["methods"],
        solver=ReplanParams(total_budget_s=10, num_workers=8),
    )
    deadline = time.monotonic() + config["max_wall_minutes"] * 60
    rows: list[dict[str, Any]] = list(prior_rows)
    pending = [
        {
            "source_case_id": source_id,
            "case_id": case.case_id,
            "repeat": case.repeat,
            "method": method,
        }
        for source_id, case, method in jobs
    ]
    outputs = []
    try:
        for name, payload in prior_payloads.items():
            path = run.write_json(name, payload)
            original = next(row for row in prior_rows if row["path"] == name)
            if sha(path.read_bytes()) != original["sha256"]:
                raise ValueError("resume row serialization mismatch")
            outputs.append(name)
        run.write_json("methods/coverage.json", index)
        outputs.append("methods/coverage.json")
        run.write_json(
            "methods/index.json", {"schema_version": 1, "rows": rows, "pending": pending}
        )
        outputs.append("methods/index.json")
        for source_id, case, method in jobs:
            identity = {
                "source_case_id": source_id,
                "case_id": case.case_id,
                "repeat": case.repeat,
                "method": method,
            }
            if time.monotonic() + config["solver_seconds"] > deadline:
                continue
            calls = 0
            original_solve = cp_model.CpSolver.solve

            def counted(solver: Any, *args: Any, **kwargs: Any) -> Any:
                nonlocal calls
                calls += 1
                return original_solve(solver, *args, **kwargs)

            memory = _MemorySampler()
            memory.start()
            wall_start, cpu_start = time.perf_counter(), time.process_time()
            try:
                with patch.object(cp_model.CpSolver, "solve", counted):
                    result = execute_method(case, method, experiment_config)
            except Exception as error:
                result = MethodResult(
                    status="error", plan=None, reason=f"{type(error).__name__}: {error}"
                )
            wall, cpu = time.perf_counter() - wall_start, time.process_time() - cpu_start
            memory.stop()
            try:
                row = measure(case, method, result)
                validation = (
                    validate(
                        case.instance, result.plan, base=case.base, context=case.context
                    ).model_dump(mode="json")
                    if result.plan
                    else None
                )
            except Exception as error:
                result = MethodResult(
                    status="error",
                    plan=None,
                    reason=f"measurement {type(error).__name__}: {error}",
                    elapsed_s=wall,
                )
                row = measure(case, method, result)
                validation = None
            cost = {
                "wall_seconds": wall,
                "cpu_seconds": cpu,
                "sampled_peak_working_set_bytes": memory.peak,
                "solver_calls": calls,
                "configured_workers": case.params.num_workers,
            }
            name = f"methods/rows/{case.case_id}-r{case.repeat}-{method}.json"
            path = run.write_json(
                name,
                {
                    "case": case.model_dump(mode="json"),
                    "result": result.model_dump(mode="json"),
                    "row": row.model_dump(mode="json"),
                    "validation": validation,
                    "cost": cost,
                },
            )
            outputs.append(name)
            rows.append(
                {
                    **identity,
                    "status": result.status,
                    "path": name,
                    "sha256": sha(path.read_bytes()),
                    "input_sha256": row.input_sha256,
                    "event_sha256": row.event_sha256,
                    "cost": cost,
                }
            )
            pending.remove(identity)
            run.write_json(
                "methods/index.json", {"schema_version": 1, "rows": rows, "pending": pending}
            )
        run.write_json(
            "methods/index.json", {"schema_version": 1, "rows": rows, "pending": pending}
        )
        run.finish("partial" if pending else "completed", outputs=outputs)
    except BaseException:
        run.finish("failed", outputs=outputs)
        raise
    return run.dir


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs-run", required=True, type=Path)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--root", default=Path("artifacts"), type=Path)
    parser.add_argument("--resume-run", type=Path)
    args = parser.parse_args()
    print(run_methods(ArtifactStore(args.root), args.inputs_run, args.config, args.resume_run))


if __name__ == "__main__":
    main()
