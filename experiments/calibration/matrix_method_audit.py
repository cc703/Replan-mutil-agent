"""Independently audit frozen source inputs and every recorded method attempt."""

import argparse
import json
import math
import stat
from contextlib import ExitStack, contextmanager
from collections.abc import Iterator
from tempfile import TemporaryDirectory
from pathlib import Path
from typing import Any

import yaml
from experiments.calibration.matrix_audit_inputs import audited_matrix_inputs, audited_reconstructed
from experiments.calibration.matrix_inputs import read_link, sha, source_paths_in_store
from experiments.calibration.matrix_methods import parse_config
from experiments.calibration.matrix_registry import LEVELS, registry
from experiments.calibration.matrix_source_session import _capture
from experiments.cases import _post
from experiments.contracts import Case, MethodResult
from experiments.metrics import measure
from experiments.repeats import expand_repeats
from scheduler_core.io.artifacts import Run
from scheduler_core.io.paths import inside, relative_path
from scheduler_core.models import DeviceOutage, Instance, Plan, ReplanParams
from scheduler_core.validate import validate


def _json(data: bytes) -> Any:
    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        result = {}
        for k, v in items:
            if k in result:
                raise ValueError("duplicate JSON key")
            result[k] = v
        return result

    return json.loads(
        data,
        object_pairs_hook=pairs,
        parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite")),
    )


def audit_inputs(root: Path, inputs: Path) -> tuple[dict[str, Any], dict[str, Case]]:
    """Re-audit physical source archives and compare every frozen cell to its source."""
    return _audit_inputs(root, inputs, root.absolute())


def _audit_inputs(
    root: Path, inputs: Path, source_root: Path
) -> tuple[dict[str, Any], dict[str, Case]]:
    source = Run(root, inputs.absolute())
    manifest = source.manifest
    if manifest.name != "matrix-method-inputs" or manifest.status != "completed":
        raise ValueError("input freeze not completed")
    raw_config = (source.dir / "config.yaml").read_bytes()
    config = yaml.safe_load(raw_config)
    if sha(raw_config) != manifest.metadata.get("source_config_sha256"):
        raise ValueError("source config hash mismatch")
    paths = source_paths_in_store(source_root, config)
    if "inputs/index.json" not in manifest.outputs:
        raise ValueError("unregistered index")
    raw = (source.dir / "inputs/index.json").read_bytes()
    if sha(raw) != manifest.metadata.get("input_index_sha256"):
        raise ValueError("input index hash mismatch")
    index = _json(raw)
    if set(index) != {"schema_version", "sources", "cells"} or index["schema_version"] != 1:
        raise ValueError("invalid index")
    bindings = index["sources"]
    if len(bindings) < 4 or [x["run"] for x in bindings[:4]] != [
        p.relative_to(source_root).as_posix() for p in paths
    ]:
        raise ValueError("source bindings mismatch")
    all_paths = []
    for binding in bindings:
        if set(binding) != {"run", "manifest_sha256"}:
            raise ValueError("bad source binding")
        path = source_root / relative_path(binding["run"], reserved=False)
        inside(source_root, path)
        if sha((path / "manifest.json").read_bytes()) != binding["manifest_sha256"]:
            raise ValueError("source manifest hash mismatch")
        if path in all_paths:
            raise ValueError("duplicate source binding")
        all_paths.append(path)
    if manifest.inputs != [x["run"] for x in bindings]:
        raise ValueError("manifest source list mismatch")
    observations = (
        audited_matrix_inputs(source.dir / "config.yaml", source_root, all_paths[4:])
        if len(all_paths) > 4
        else audited_reconstructed(source.dir / "config.yaml")
    )
    by_id = {x["case_id"]: x for x in observations}
    if len(by_id) != len(observations):
        raise ValueError("duplicate source coordinates")
    expected = registry()
    if len(index["cells"]) != 810 or set(by_id) != {x["case_id"] for x in expected}:
        raise ValueError("registry mismatch")
    cases = {}
    for entry, coord in zip(index["cells"], expected, strict=True):
        if (
            set(entry) != set(coord) | {"initial_status", "initial"}
            or any(entry[k] != coord[k] for k in coord if k != "events")
            or set(entry["events"]) != set(LEVELS)
        ):
            raise ValueError("coordinate mismatch")
        item = by_id[coord["case_id"]]
        initial_status = item["initial_status"] if item else "PENDING"
        if initial_status == "PENDING" or set(item["events"]) != set(LEVELS):
            raise ValueError("source coverage pending or missing")
        if any(item["events"][level]["status"] == "PENDING" for level in LEVELS):
            raise ValueError("source coverage pending or missing")
        if entry["initial_status"] != initial_status:
            raise ValueError("initial status mismatch")
        instance = (
            Instance.model_validate(item["instance"])
            if item and item["instance"] is not None
            else None
        )
        if instance is None and initial_status == "certified":
            raise ValueError("certified initial without instance")
        if (entry["initial"] is not None) != (instance is not None):
            raise ValueError("initial availability mismatch")
        base_case = None
        if instance is not None:
            assert item is not None
            if instance.now != item["initial_now"]:
                raise ValueError("source initial clock mismatch")
            base_case = Case(
                case_id=coord["case_id"],
                experiment="e1",
                scale=coord["scale"].lower(),
                seed=coord["seed"],
                repeat=0,
                factor="method",
                factor_value="default",
                severity="none",
                slot_minutes=instance.axis.slot_minutes,
                instance=instance,
                base=None,
                events=[],
                context=None,
                params=ReplanParams(seed=coord["seed"], total_budget_s=10, num_workers=8),
                metadata={
                    "source_case_id": coord["case_id"],
                    "utilization": coord["load"] / 100,
                    "deadline_tightness": coord["tightness"] / 100,
                },
            )
            actual = Case.model_validate_json(read_link(source, entry["initial"]))
            if actual != base_case:
                raise ValueError("initial differs from audited source")
            cases[actual.case_id] = actual
        for level in LEVELS:
            row = entry["events"][level]
            expected_event = (
                item["events"][level] if item else {"status": "PENDING", "event": None, "now": None}
            )
            if (
                set(row) != {"status", "input"}
                or row["status"] != expected_event["status"]
                or (row["input"] is not None) != (expected_event["event"] is not None)
            ):
                raise ValueError("event status or availability mismatch")
            if row["input"] is None:
                continue
            if (
                base_case is None
                or item is None
                or item["baseline"] is None
                or initial_status != "certified"
                or row["status"] not in ("certified", "ACCEPTED")
            ):
                raise ValueError("event lacks certified source")
            base = Plan.model_validate(item["baseline"])
            event_case = base_case.model_copy(
                deep=True,
                update={
                    "case_id": f"{coord['case_id']}-{level}",
                    "experiment": "e2",
                    "severity": level,
                    "base": base,
                },
            )
            event_case = _post(event_case, DeviceOutage.model_validate(expected_event["event"]))
            if (
                event_case.context is None
                or event_case.context.snapshot is None
                or event_case.context.snapshot.as_of != expected_event["now"]
            ):
                raise ValueError("event clock mismatch")
            actual = Case.model_validate_json(read_link(source, row["input"]))
            if actual != event_case:
                raise ValueError("event case differs from source")
            cases[actual.case_id] = actual
    return index, cases


def _key(row: dict[str, Any]) -> tuple[str, str, int, str]:
    return row["source_case_id"], row["case_id"], row["repeat"], row["method"]


def audit_shard(
    root: Path,
    path: Path,
    inputs: Path,
    index: dict[str, Any],
    cases: dict[str, Case],
    visited: set[Path] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Verify a shard's full expected job set, frozen cases, costs and independent validation."""
    run = Run(root, path.absolute())
    visited = set() if visited is None else visited
    if run.dir in visited:
        raise ValueError("resume cycle")
    visited.add(run.dir)
    manifest = run.manifest
    if manifest.name != "matrix-methods" or manifest.status not in (
        "completed",
        "partial",
        "failed",
    ):
        raise ValueError("unsupported shard status")
    source = Run(root, inputs.absolute())
    resume_keys = ("resume_manifest_sha256", "resume_index_sha256")
    flags = [key in manifest.metadata for key in resume_keys]
    if (
        any(flags) != all(flags)
        or len(manifest.inputs) != (2 if all(flags) else 1)
        or manifest.inputs[0] != source.dir.relative_to(root.absolute()).as_posix()
        or manifest.metadata.get("input_manifest_sha256")
        != sha((source.dir / "manifest.json").read_bytes())
        or manifest.metadata.get("input_index_sha256")
        != sha((source.dir / "inputs/index.json").read_bytes())
    ):
        raise ValueError("shard input binding mismatch")
    config = parse_config((run.dir / "config.yaml").read_bytes())
    if (
        "methods/index.json" not in manifest.outputs
        or "methods/coverage.json" not in manifest.outputs
        or _json((run.dir / "methods/coverage.json").read_bytes()) != index
    ):
        raise ValueError("shard index/coverage missing or changed")
    records = _json((run.dir / "methods/index.json").read_bytes())
    if set(records) != {"schema_version", "rows", "pending"} or records["schema_version"] != 1:
        raise ValueError("invalid method index")
    expected = {}
    for cell in index["cells"]:
        if cell["scale"] not in config["scales"] or cell["seed"] not in config["seeds"]:
            continue
        if cell["initial_status"] == "PENDING":
            raise ValueError("selected coverage pending")
        for cid in [cell["case_id"]] + [f"{cell['case_id']}-{x}" for x in LEVELS]:
            if cid not in cases:
                continue
            case = cases[cid]
            for repeated in expand_repeats(case, 3):
                for method in config["methods"][case.experiment]:
                    expected[(cell["case_id"], cid, repeated.repeat, method)] = repeated
    entries = records["rows"] + records["pending"]
    keys = [_key(x) for x in entries]
    if len(keys) != len(set(keys)) or set(keys) != set(expected):
        raise ValueError("missing, duplicate or unregistered attempt")
    if (manifest.status == "completed") != (not records["pending"]) and manifest.status != "failed":
        raise ValueError("manifest/pending mismatch")
    checked = []
    for entry in records["rows"]:
        key = _key(entry)
        if set(entry) != {
            "source_case_id",
            "case_id",
            "repeat",
            "method",
            "status",
            "path",
            "sha256",
            "input_sha256",
            "event_sha256",
            "cost",
        }:
            raise ValueError("bad row index fields")
        expected_path = f"methods/rows/{key[1]}-r{key[2]}-{key[3]}.json"
        if entry["path"] != expected_path or expected_path not in manifest.outputs:
            raise ValueError("unregistered row path")
        raw = (run.dir / expected_path).read_bytes()
        if sha(raw) != entry["sha256"]:
            raise ValueError("row hash mismatch")
        payload = _json(raw)
        if set(payload) != {"case", "result", "row", "validation", "cost"}:
            raise ValueError("bad payload fields")
        case = Case.model_validate(payload["case"])
        result = MethodResult.model_validate(payload["result"])
        if case != expected[key] or entry["status"] != result.status:
            raise ValueError("case, seed, or status mismatch")
        row = measure(case, key[3], result).model_dump(mode="json")
        validation = (
            validate(case.instance, result.plan, base=case.base, context=case.context).model_dump(
                mode="json"
            )
            if result.plan
            else None
        )
        if (
            row != payload["row"]
            or validation != payload["validation"]
            or entry["input_sha256"] != row["input_sha256"]
            or entry["event_sha256"] != row["event_sha256"]
        ):
            raise ValueError("measurement or independent validation mismatch")
        cost = payload["cost"]
        if (
            cost != entry["cost"]
            or set(cost)
            != {
                "wall_seconds",
                "cpu_seconds",
                "sampled_peak_working_set_bytes",
                "solver_calls",
                "configured_workers",
            }
            or cost["configured_workers"] != 8
            or type(cost["solver_calls"]) is not int
            or cost["solver_calls"] < 0
        ):
            raise ValueError("invalid cost")
        for name in ("wall_seconds", "cpu_seconds", "sampled_peak_working_set_bytes"):
            value = cost[name]
            if (value is None and name != "sampled_peak_working_set_bytes") or (
                value is not None
                and (type(value) not in (int, float) or not math.isfinite(value) or value < 0)
            ):
                raise ValueError("invalid measured cost")
        checked.append(
            {
                **entry,
                "row": row,
                "scale": case.scale,
                "load": case.metadata["utilization"],
                "tightness": case.metadata["deadline_tightness"],
            }
        )
    for pending in records["pending"]:
        if set(pending) != {"source_case_id", "case_id", "repeat", "method"}:
            raise ValueError("bad pending fields")
    if all(flags):
        prior_path = root / relative_path(manifest.inputs[1], reserved=False)
        inside(root, prior_path)
        prior = Run(root, prior_path)
        if (
            prior.manifest.status != "partial"
            or (prior.dir / "config.yaml").read_bytes() != (run.dir / "config.yaml").read_bytes()
            or sha((prior.dir / "manifest.json").read_bytes())
            != manifest.metadata["resume_manifest_sha256"]
            or sha((prior.dir / "methods/index.json").read_bytes())
            != manifest.metadata["resume_index_sha256"]
        ):
            raise ValueError("resume binding mismatch")
        prior_rows, _ = audit_shard(root, prior.dir, inputs, index, cases, visited)
        current = {_key(row): row for row in checked}
        if any(current.get(_key(row)) != row for row in prior_rows):
            raise ValueError("resume changed prior completed result")
    visited.remove(run.dir)
    return checked, records["pending"]


def _capture_runs(root: Path, inputs: Path, shards: list[Path]) -> dict[Path, dict[str, bytes]]:
    """Capture the input and each shard including all resume ancestors."""
    captures: dict[Path, dict[str, bytes]] = {}
    root = root.absolute()
    pending = [inputs.absolute(), *(path.absolute() for path in shards)]
    while pending:
        path = pending.pop()
        inside(root, path)
        if path in captures:
            continue
        files = _capture(path)
        captures[path] = files
        manifest = _json(files["manifest.json"])
        if manifest.get("name") == "matrix-methods" and "resume_manifest_sha256" in manifest.get(
            "metadata", {}
        ):
            previous = root / relative_path(manifest["inputs"][1], reserved=False)
            inside(root, previous)
            pending.append(previous)
    return captures


@contextmanager
def _method_view(
    root: Path, inputs: Path, shards: list[Path]
) -> Iterator[tuple[Path, Path, list[Path]]]:
    """Use a private read-only copy of all captured method archives."""
    root = root.absolute()
    temporary = root / "tmp"
    inside(root, temporary)
    temporary.mkdir(exist_ok=True)
    originals = _capture_runs(root, inputs, shards)
    if any(temporary.is_relative_to(path) for path in originals):
        raise ValueError("invalid method archive directory")
    with TemporaryDirectory(dir=temporary, prefix="method-view-") as folder, ExitStack() as cleanup:
        mirror = Path(folder)
        for original, files in originals.items():
            dest = mirror / original.relative_to(root)
            for name, data in files.items():
                output = dest / name
                output.parent.mkdir(parents=True, exist_ok=True)
                with output.open("xb") as stream:
                    stream.write(data)
                output.chmod(stat.S_IREAD)
                cleanup.callback(output.chmod, stat.S_IREAD | stat.S_IWRITE)
        try:
            yield (
                mirror,
                mirror / inputs.absolute().relative_to(root),
                [mirror / path.absolute().relative_to(root) for path in shards],
            )
        finally:
            for original, files in originals.items():
                if (
                    _capture(original) != files
                    or _capture(mirror / original.relative_to(root)) != files
                ):
                    raise ValueError("audit archive changed during invocation")


def audit(root: Path, inputs: Path, shards: list[Path]) -> dict[str, Any]:
    with _method_view(root, inputs, shards) as (mirror, frozen_inputs, frozen_shards):
        index, cases = _audit_inputs(mirror, frozen_inputs, root.absolute())
        rows, pending = [], []
        seen: set[tuple[str, str, int, str]] = set()
        for shard in frozen_shards:
            checked, waiting = audit_shard(mirror, shard, frozen_inputs, index, cases)
            keys = {_key(x) for x in checked + waiting}
            if seen & keys:
                raise ValueError("overlapping shards")
            seen |= keys
            rows.extend(checked)
            pending.extend(waiting)
        return {"cells": index["cells"], "rows": rows, "pending": pending}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("artifacts"))
    parser.add_argument("--inputs-run", type=Path, required=True)
    parser.add_argument("--methods-run", type=Path, action="append", default=[])
    args = parser.parse_args()
    print(
        json.dumps(
            audit(args.root, args.inputs_run, args.methods_run), ensure_ascii=False, allow_nan=False
        )
    )


if __name__ == "__main__":
    main()
