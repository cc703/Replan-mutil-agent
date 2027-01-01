"""Audit a matrix shard against its registered coordinates and source evidence."""

import argparse
import json
import math
import stat
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from experiments.calibration.matrix_audit_evidence import check_accepted, check_cell
from experiments.calibration.matrix_cells import base_cell, derive, make_donor
from experiments.calibration.matrix_config import parse_config
from experiments.calibration.matrix_registry import LEVELS, registry, select
from experiments.calibration.matrix_source_session import _SourceSession, _capture
from experiments.calibration.s0_audit import check_run
from experiments.calibration.s2_audit import check_initial
from experiments.calibration.s1_records import S1Cell, read_evidence, sha256_file
from scheduler_core.io.artifacts import Run
from scheduler_core.io.paths import inside, relative_path


def _sources(manifest: Any, session: _SourceSession | None) -> _SourceSession:
    keys = ("root", "s0_cases", "s0_certified", "s1", "s2")
    paths = {key: Path(manifest.metadata[f"source_{key}_path"]).absolute() for key in keys}
    if session is None:
        session = _SourceSession.from_paths(paths)
    if paths != session.paths:
        raise ValueError("shard source paths differ")
    if session.hashes != {
        key: manifest.metadata[f"source_{key}_manifest_sha256"] for key in keys[1:]
    }:
        raise ValueError("source manifest hash mismatch")
    return session


@contextmanager
def _coverage_view(
    root: Path, coverage: Path, session: _SourceSession | None = None
) -> Iterator[tuple[Path, Path]]:
    """Bind all bytes for one shard and its ancestry, preserving external run identities."""
    root, coverage = root.absolute(), coverage.absolute()
    temporary = root / "tmp"
    inside(root, temporary)
    temporary.mkdir(exist_ok=True)
    originals: dict[Path, dict[str, bytes]] = {}
    with TemporaryDirectory(dir=temporary, prefix="cv-") as folder, ExitStack() as cleanup:
        mirror = Path(folder)
        cursor = coverage
        while True:
            inside(root, cursor)
            relative = relative_path(cursor.relative_to(root).as_posix(), reserved=False)
            if cursor in originals:
                raise ValueError("resume ancestry cycle")
            if temporary.is_relative_to(cursor) or mirror.is_relative_to(cursor):
                raise ValueError("invalid coverage directory")
            files = _capture(cursor)
            originals[cursor] = files
            if session is not None:
                session.bind_coverage(cursor, files)
            dest = mirror / relative
            for name, data in files.items():
                output = dest / name
                output.parent.mkdir(parents=True, exist_ok=True)
                with output.open("xb") as stream:
                    stream.write(data)
                output.chmod(stat.S_IREAD)
                cleanup.callback(output.chmod, stat.S_IREAD | stat.S_IWRITE)
            manifest = Run(mirror, dest).manifest
            if len(set(manifest.outputs)) != len(manifest.outputs):
                raise ValueError("duplicate coverage output")
            prior = manifest.metadata.get("resume_run_path")
            if prior is None:
                break
            if not isinstance(prior, str) or not Path(prior).is_absolute():
                raise ValueError("invalid resume path")
            cursor = Path(prior).absolute()
        yield mirror, mirror / coverage.relative_to(root)
        for original, files in originals.items():
            if (
                _capture(original) != files
                or _capture(mirror / original.relative_to(root)) != files
            ):
                raise ValueError("coverage archive changed during audit")


def _registry(index: Any, indexes: dict[str, Any], session: _SourceSession) -> None:
    expected = registry()
    map0 = {
        (e["scale"], e["seed"]): e
        for e in indexes["s0_certified"]["cases"]
        if e["gradient"] == "R3"
    }
    map1 = {e["case_id"]: e for e in indexes["s1"]["cells"]}
    map2 = {e["case_id"]: e for e in indexes["s2"]["cells"]}
    for row in expected:
        if row["batch"] != "RECONSTRUCTED":
            continue
        sid = f"{row['scale'].lower()}-{row['seed']}-u{row['load']}"
        if row["load"] == 60 and row["tightness"] == 25:
            archive, entry = "s0_certified", map0[(row["scale"], row["seed"])]
        elif row["tightness"] == 25:
            archive, entry = "s1", map1[sid]
        else:
            archive, entry = "s2", map2[f"{sid}-t{row['tightness']}"]
        row["source"] = {"archive": archive, "entry": entry}
        if archive == "s0_certified":
            row["status"] = entry["status"]
            row["events"] = {level: entry["events"][level]["status"] for level in LEVELS}
        else:
            link = entry["outcome"]
            outcome = session.read(archive, link["path"], link["sha256"])
            row["status"] = outcome["initial"]["status"]
            row["events"] = {level: outcome["events"][level]["status"] for level in LEVELS}
    if index != {"schema_version": 1, "cells": expected}:
        raise ValueError("registry mismatch")


def _normalized(record: dict[str, Any]) -> dict[str, Any]:
    """Normalize only the three instance fields modeled as sets."""
    from copy import deepcopy

    value = deepcopy(record)
    # S0 event proofs embed the post-event instance under case, whereas
    # construction records store the two instances under cell/source_cell.
    for key in ("cell", "source_cell", "case"):
        container = value.get(key)
        if isinstance(container, dict):
            instance = container.get("instance")
            if isinstance(instance, dict):
                for collection, field in (
                    ("persons", "skills"),
                    ("tasks", "required_skills"),
                    ("devices", "capabilities"),
                ):
                    for item in instance.get(collection, []):
                        entries = item.get(field)
                        if not isinstance(entries, list) or not all(
                            isinstance(v, str) for v in entries
                        ):
                            raise ValueError("invalid serialized instance set")
                        if len(entries) != len(set(entries)):
                            raise ValueError("duplicate serialized instance set member")
                        item[field] = sorted(entries)
    return value


def _index(index: Any, chosen: list[dict[str, Any]]) -> None:
    if (
        not isinstance(index, dict)
        or set(index) != {"schema_version", "cells"}
        or index["schema_version"] != 1
    ):
        raise ValueError("invalid shard index")
    if len(index["cells"]) != len(chosen):
        raise ValueError("incomplete shard index")
    for link, item in zip(index["cells"], chosen, strict=True):
        cid = item["case_id"]
        if set(link) != {"case_id", "cell", "outcome"} or link["case_id"] != cid:
            raise ValueError("invalid shard identity")
        for kind in ("cell", "outcome"):
            value = link[kind]
            if set(value) != {"path", "sha256"} or value["path"] != f"coverage/{kind}s/{cid}.json":
                raise ValueError("invalid shard evidence link")


def _audit(
    root: Path,
    coverage: Path,
    session: _SourceSession | None,
    inputs: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    with _coverage_view(root, coverage, session) as (mirror, shard):
        bound = _sources(check_run(mirror, shard), session)
        report = _audit_bound(mirror, shard, root.absolute(), set(), bound)
        if inputs is not None:
            inputs.extend(_read_inputs(mirror, shard))
        bound.verify()
    return report


def _audit_bound(
    root: Path, coverage: Path, original_root: Path, visited: set[Path], session: _SourceSession
) -> dict[str, Any]:
    """Audit one shard and its immutable ancestry."""
    root, coverage = root.absolute(), coverage.absolute()
    if coverage in visited:
        raise ValueError("resume ancestry cycle")
    visited.add(coverage)
    manifest = check_run(root, coverage)
    if manifest.name != "matrix-calibration":
        raise ValueError("unexpected matrix run")
    config = parse_config((coverage / "config.yaml").read_bytes())
    chosen = select(config["batch"], config["scale"], config["first_seed"])
    indexes = _sources(manifest, session).indexes()
    run = Run(root, coverage)
    _registry(read_evidence(run, "coverage/registry.json"), indexes, session)
    index = read_evidence(run, "coverage/index.json")
    _index(index, chosen)
    donors: dict[tuple[str, int], Any] = {}
    bases: dict[tuple[str, int, int], Any] = {}
    rows: list[dict[str, Any]] = []
    observations: list[dict[str, Any]] = []
    partial = False
    for item, link in zip(chosen, index["cells"], strict=True):
        cid = item["case_id"]
        record = read_evidence(run, link["cell"]["path"], link["cell"]["sha256"])
        if record.get("case_id") != cid:
            raise ValueError("cell identity mismatch")
        wall = record.pop("construction_wall_seconds", None)
        source_link = record.pop("source_link", None)
        if type(wall) not in (int, float) or not math.isfinite(wall) or wall < 0:
            raise ValueError("invalid construction duration")
        if record["status"] != "BUDGET_EXHAUSTED":
            key = (item["scale"], item["seed"], item["load"])
            if key not in bases:
                if item["seed"] < 3:
                    sid = f"{item['scale'].lower()}-{item['seed']}-u95"
                    old = next(e for e in indexes["s1"]["cells"] if e["case_id"] == sid)["cell"]
                    bases[key] = S1Cell.model_validate(
                        session.read("s1", old["path"], old["sha256"])
                    )
                else:
                    dk = key[:2]
                    if dk not in donors:
                        donors[dk] = make_donor(*dk)
                        archived = read_evidence(
                            run, f"coverage/donors/{dk[0].lower()}-{dk[1]}.json"
                        )
                        if _normalized({"cell": archived}) != _normalized(
                            {"cell": donors[dk].model_dump(mode="json")}
                        ):
                            raise ValueError("donor reconstruction mismatch")
                    bases[key] = base_cell(donors[dk], item["load"])
            if item["seed"] < 3:
                sid = f"{item['scale'].lower()}-{item['seed']}-u95"
                old = next(e for e in indexes["s1"]["cells"] if e["case_id"] == sid)["cell"]
                expected_source = {"archive": "s1", **old}
            else:
                path = f"coverage/donors/{item['scale'].lower()}-{item['seed']}.json"
                expected_source = {
                    "archive": "this_run",
                    "path": path,
                    "sha256": sha256_file(coverage / path),
                }
            if source_link != expected_source:
                raise ValueError("donor source link mismatch")
            base = bases[key]
            expected = (
                derive(base, item["tightness"])
                if base is not None
                else {
                    "case_id": cid,
                    "status": "INIT_NOT_CONSTRUCTED",
                    "reason": "S0_DONOR_UNAVAILABLE",
                }
            )
            if _normalized(record) != _normalized(expected):
                raise ValueError(f"construction mismatch: {cid}")
        elif source_link is not None or record != {
            "case_id": cid,
            "status": "BUDGET_EXHAUSTED",
            "reason": "CONSTRUCTION_DEADLINE",
        }:
            raise ValueError("invalid construction budget status")
        outcome = read_evidence(run, link["outcome"]["path"], link["outcome"]["sha256"])
        if (
            set(outcome)
            != {
                "case_id",
                "initial",
                "events",
                "certification_wall_seconds",
                "certification_cpu_seconds",
                "initial_wall_seconds",
                "event_wall_seconds",
                "solver_calls",
            }
            or outcome["case_id"] != cid
            or set(outcome["events"]) != set(LEVELS)
        ):
            raise ValueError("invalid outcome")
        for name in (
            "certification_wall_seconds",
            "certification_cpu_seconds",
            "initial_wall_seconds",
        ):
            value = outcome[name]
            if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
                raise ValueError("invalid measured duration")
        times = outcome["event_wall_seconds"]
        if (
            not isinstance(times, dict)
            or set(times) not in (set(), set(LEVELS))
            or any(
                type(v) not in (int, float) or not math.isfinite(v) or v < 0 for v in times.values()
            )
        ):
            raise ValueError("invalid event durations")
        initial = outcome["initial"]
        expected_calls = int(
            record["status"] == "CONSTRUCTED" and initial["status"] != "BUDGET_EXHAUSTED"
        )
        if type(outcome["solver_calls"]) is not int or outcome["solver_calls"] != expected_calls:
            raise ValueError("invalid solver count")
        if bool(times) != (initial["status"] == "certified"):
            raise ValueError("invalid event duration coverage")
        if record["status"] == "CONSTRUCTED":
            cell = S1Cell.model_validate(record["cell"])
            check_cell(cell)
            baseline = check_initial(initial, cell)
        else:
            cell, baseline = None, None
            if initial != {"status": record["status"], "result": None, "validation": None}:
                raise ValueError("unavailable initial mismatch")
        for level in LEVELS:
            saved = outcome["events"][level]
            if baseline is not None and cell is not None:
                from experiments.calibration.matrix_audit_evidence import replay_for_audit

                expected = replay_for_audit(cell, baseline, level, saved)
                if saved != expected and _normalized(saved) != _normalized(expected):
                    raise ValueError(f"event replay mismatch: {cid}/{level}")
                if saved["status"] in {"certified", "ACCEPTED"}:
                    check_accepted(cell, initial, level, saved)
            else:
                from experiments.calibration.s1_classify import unavailable_events

                status = (
                    "BUDGET_EXHAUSTED"
                    if initial["status"] == "BUDGET_EXHAUSTED"
                    else (
                        "INIT_UNRESOLVED"
                        if cell is not None
                        else (
                            "NOT_APPLICABLE_INIT_PROVEN_INFEASIBLE"
                            if initial["status"] == "INIT_PROVEN_INFEASIBLE"
                            else "INIT_NOT_CONSTRUCTED"
                        )
                    )
                )
                if saved != unavailable_events(status)[level]:
                    raise ValueError("unavailable event mismatch")
            partial |= saved["status"] == "BUDGET_EXHAUSTED"
            rows.append({**item, "severity": level, "event": saved})
        partial |= initial["status"] == "BUDGET_EXHAUSTED"
        observations.append(
            {
                "case_id": cid,
                "initial_status": initial["status"],
                "events": {level: outcome["events"][level]["status"] for level in LEVELS},
                "source": str(original_root / coverage.relative_to(root)),
            }
        )
    if read_evidence(run, "coverage/rows.json") != rows or partial != (
        manifest.status == "partial"
    ):
        raise ValueError("rows or manifest status mismatch")
    _check_resume(root, coverage, manifest, run, index, original_root, visited, session)
    visited.remove(coverage)
    return {
        "cells": len(chosen),
        "rows": len(rows),
        "manifest_sha256": sha256_file(coverage / "manifest.json"),
        "observations": observations,
    }


def _check_resume(
    root: Path,
    coverage: Path,
    manifest: Any,
    run: Run,
    index: Any,
    original_root: Path,
    visited: set[Path],
    session: _SourceSession,
) -> None:
    keys = ("resume_run_path", "resume_manifest_sha256", "resume_index_sha256")
    present = [key in manifest.metadata for key in keys]
    if not any(present):
        if (coverage / "coverage/resume.json").exists():
            raise ValueError("unbound resume evidence")
        return
    if not all(present):
        raise ValueError("incomplete resume metadata")
    original_prior = Path(manifest.metadata[keys[0]]).absolute()
    prior = root / relative_path(
        original_prior.relative_to(original_root).as_posix(), reserved=False
    )
    if (
        sha256_file(prior / "manifest.json") != manifest.metadata[keys[1]]
        or sha256_file(prior / "coverage/index.json") != manifest.metadata[keys[2]]
    ):
        raise ValueError("resume hash mismatch")
    prior_run = Run(root, prior)
    if (
        prior_run.manifest.status != "partial"
        or (prior / "config.yaml").read_bytes() != (coverage / "config.yaml").read_bytes()
    ):
        raise ValueError("resume prior status or config mismatch")
    _audit_bound(root, prior, original_root, visited, session)
    old_index = read_evidence(prior_run, "coverage/index.json", manifest.metadata[keys[2]])
    expected = {
        "schema_version": 1,
        "run_path": str(original_prior),
        "manifest_sha256": manifest.metadata[keys[1]],
        "index_sha256": manifest.metadata[keys[2]],
        "cells": old_index["cells"],
    }
    if read_evidence(run, "coverage/resume.json") != expected:
        raise ValueError("resume provenance mismatch")
    for old, new in zip(old_index["cells"], index["cells"], strict=True):
        if old["case_id"] != new["case_id"]:
            raise ValueError("resume identity mismatch")
        old_cell = read_evidence(prior_run, old["cell"]["path"], old["cell"]["sha256"])
        new_cell = read_evidence(run, new["cell"]["path"], new["cell"]["sha256"])
        old_out = read_evidence(prior_run, old["outcome"]["path"], old["outcome"]["sha256"])
        new_out = read_evidence(run, new["outcome"]["path"], new["outcome"]["sha256"])
        if old_cell["status"] != "BUDGET_EXHAUSTED" and old_cell != new_cell:
            raise ValueError("resume changed frozen construction")
        if old_out["initial"]["status"] != "BUDGET_EXHAUSTED":
            if old_out["initial"] != new_out["initial"]:
                raise ValueError("resume changed frozen baseline")
            for level in LEVELS:
                if (
                    old_out["events"][level]["status"] != "BUDGET_EXHAUSTED"
                    and old_out["events"][level] != new_out["events"][level]
                ):
                    raise ValueError("resume changed frozen event")


def audit(root: Path, coverage: Path) -> dict[str, Any]:
    """Fully audit a shard and its ancestry without trusting caller-supplied cache."""
    return _audit(root, coverage, None)


def audit_many(
    sources: Path, root: Path, coverages: list[Path]
) -> tuple[dict[str, Path], list[dict[str, Any]]]:
    """Audit shared sources once and validate every shard against those sources."""
    session = _SourceSession(sources)
    reports = [_audit(root, coverage, session) for coverage in coverages]
    session.finish()
    return session.paths, reports


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--coverage-run", required=True, type=Path)
    parser.add_argument("--root", type=Path, default=Path("artifacts"))
    args = parser.parse_args()
    print(json.dumps(audit(args.root, args.coverage_run), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()


def audited_inputs(root: Path, coverage: Path) -> list[dict[str, Any]]:
    """Return witness-free physical inputs from one shard after full audit.

    This is a read-only source API, not a durable freeze. Callers must serialize
    the returned values to an immutable input run before invoking methods.
    """
    inputs: list[dict[str, Any]] = []
    _audit(root, coverage, None, inputs)
    return inputs


def _read_inputs(root: Path, coverage: Path) -> list[dict[str, Any]]:
    run = Run(root.absolute(), coverage.absolute())
    index = read_evidence(run, "coverage/index.json")
    result = []
    for link in index["cells"]:
        record = read_evidence(run, link["cell"]["path"], link["cell"]["sha256"])
        outcome = read_evidence(run, link["outcome"]["path"], link["outcome"]["sha256"])
        cell = S1Cell.model_validate(record["cell"]) if record["status"] == "CONSTRUCTED" else None
        initial = outcome["initial"]
        baseline = initial["result"]["plan"] if initial["status"] == "certified" else None
        events = {}
        for level in LEVELS:
            row = outcome["events"][level]
            event = row["event"] if row["status"] in ("certified", "ACCEPTED") else None
            now = None
            if event is not None:
                from experiments.calibration.matrix_audit_evidence import event_now

                assert cell is not None and cell.instance is not None and baseline is not None
                now = event_now(
                    cell.instance.model_dump(mode="json"),
                    baseline,
                    event,
                    link["case_id"],
                    level,
                    cell.scale,
                    cell.seed,
                )
            events[level] = {"status": row["status"], "event": event, "now": now}
        result.append(
            {
                "case_id": link["case_id"],
                "initial_status": initial["status"],
                "instance": cell.instance.model_dump(mode="json")
                if cell and cell.instance
                else None,
                "baseline": baseline,
                "events": events,
                "initial_now": cell.instance.now if cell and cell.instance else None,
            }
        )
    return result


def audited_inputs_many(sources: Path, root: Path, coverages: list[Path]) -> list[dict[str, Any]]:
    """Fully audit all shards and return witness-free physical inputs."""
    session = _SourceSession(sources)
    inputs: list[dict[str, Any]] = []
    for coverage in coverages:
        _audit(root, coverage, session, inputs)
    session.finish()
    return inputs
