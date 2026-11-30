"""Offline audit of the saved seed-zero calibration pilot."""

import argparse
import ast
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

from experiments.calibration.construct import reconstruct
from experiments.calibration.occupancy import open_device_capacity, processing_work
from experiments.calibration.records import check_record
from experiments.cases import _post
from experiments.contracts import Case
from experiments.events import direct_affected
from scheduler_core.generate import generate_instance
from scheduler_core.io.artifacts import ArtifactStore, Run
from scheduler_core.io.paths import inside
from scheduler_core.models import DeviceOutage, Instance, Plan, ReplanParams
from scheduler_core.validate import validate
from simulator.log import content_hash

SCALES = "sml"
LEVELS = ("light", "medium", "heavy")
NAME = "e1-e2-calibration-pilot"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"duplicate JSON key {key}")
        result[key] = value
    return result


def reject_constant(value: str) -> None:
    raise ValueError(f"invalid JSON constant: {value}")


def read_json(run: Path, name: str) -> Any:
    path = run / name
    inside(run, path)
    return json.loads(
        path.read_text(encoding="utf-8"),
        object_pairs_hook=pairs,
        parse_constant=reject_constant,
    )


def expected_outputs(kind: str) -> set[str]:
    if kind == "construct":
        return {"pilot.py"} | {
            f"{s}-{n}.json"
            for s in SCALES
            for n in ("instance", "reference", "alternate", "evidence", "base")
        }
    return (
        {"methods.py"}
        | {f"{s}-{m}.json" for s in SCALES for m in ("cp_sat", "edd")}
        | {f"{s}-{v}-{m}.json" for s in SCALES for v in LEVELS for m in ("gate", "b2", "b3", "m")}
    )


def open_run(root: Path, path: Path, kind: str) -> tuple[Path, str]:
    root = root.absolute()
    path = path.absolute()
    inside(root, path)
    manifest = Run(root, path).manifest
    if (
        manifest.kind != "experiment"
        or manifest.name != NAME
        or manifest.status != ("partial" if kind == "construct" else "completed")
        or manifest.seeds != [0]
        or set(manifest.outputs) != expected_outputs(kind)
    ):
        raise ValueError(f"unexpected {kind} manifest or coverage")
    if {item.name for item in path.iterdir()} != expected_outputs(kind) | {
        "manifest.json",
        "config.yaml",
    }:
        raise ValueError("unexpected files in run")
    script = "pilot.py" if kind == "construct" else "methods.py"
    if manifest.metadata.get("script_sha256") != digest(path / script):
        raise ValueError("script hash mismatch")
    return path, digest(path / "manifest.json")


def check_provenance(root: Path, cases: Path, methods: Path) -> None:
    """Read the archived literal source path without executing archived code."""
    tree = ast.parse((methods / "methods.py").read_text(encoding="utf-8"))
    assignments = [
        node
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "src" for target in node.targets)
    ]
    if len(assignments) != 1:
        raise ValueError("missing or ambiguous archived source")
    value = assignments[0].value
    if (
        not isinstance(value, ast.Call)
        or not isinstance(value.func, ast.Name)
        or value.func.id != "Path"
        or len(value.args) != 1
        or value.keywords
        or not isinstance(value.args[0], ast.Constant)
        or not isinstance(value.args[0].value, str)
    ):
        raise ValueError("archived source is not a literal Path")
    source = Path(value.args[0].value).absolute()
    inside(root, source)
    if source.resolve() != cases.resolve():
        raise ValueError("archived source does not match construct run")
    if Run(root, cases).manifest.git.commit != Run(root, methods).manifest.git.commit:
        raise ValueError("construct and methods Git commits differ")


def check_instance_bytes(path: Path, instance: Instance) -> None:
    """Require historical ArtifactStore JSON bytes, including whitespace."""
    data = (
        json.dumps(instance.model_dump(mode="json"), ensure_ascii=False, allow_nan=False, indent=2)
        + "\n"
    ).encode("utf-8")
    inside(path.parent, path)
    if path.read_bytes() != data:
        raise ValueError(f"instance byte mismatch: {path.name}")


def event_for(instance: Instance, base: Plan, width: int, level: str) -> DeviceOutage:
    device = instance.devices[0].id
    for left, right in ((width, 2 * width), (2 * width + 1, 3 * width + 1)):
        assignments = sorted(
            (
                a
                for a in base.assignments.values()
                if a.device_id == device and left <= a.start and a.end <= right
            ),
            key=lambda a: a.start,
        )
        if level == "light":
            candidates = [(a.start, a.start + 1) for a in assignments]
        elif level == "medium":
            candidates = [
                (assignments[i].start, assignments[j].end)
                for i in range(len(assignments))
                for j in range(i, len(assignments))
            ]
        else:
            candidates = [(left, right)]
        for start, end in candidates:
            event = DeviceOutage(device_id=device, start=start, end=end)
            hit, waiting = direct_affected(base, instance, event)
            if hit and (
                (level == "light" and 10 * hit < waiting)
                or (level == "medium" and waiting <= 10 * hit <= 3 * waiting)
                or (level == "heavy" and 10 * hit > 3 * waiting)
            ):
                return event
    raise ValueError(f"no {level} event")


def check_scale(cases: Path, methods: Path, scale: str) -> dict[str, Any]:
    instance, reference, alternate = reconstruct(scale.upper())
    check_instance_bytes(cases / f"{scale}-instance.json", instance)
    for name, expected in (
        ("instance", instance),
        ("reference", reference),
        ("alternate", alternate),
    ):
        cls = Instance if name == "instance" else Plan
        actual = cls.model_validate(read_json(cases, f"{scale}-{name}.json"))
        if actual != expected:
            raise ValueError(f"{scale} {name} reconstruction mismatch")
    evidence = read_json(cases, f"{scale}-evidence.json")
    work = processing_work(instance)
    capacity = sum(open_device_capacity(instance).values())
    width = (
        (2 * len(instance.tasks) + 2)
        // 3
        * (3 + max((e.lag_min for e in instance.precedences), default=0))
    )
    reference_report = validate(instance, reference)
    alternate_report = validate(instance, alternate)
    checks = {
        "scale": scale.upper(),
        "original_hash": content_hash(generate_instance(scale.upper(), 0.6, 0.25, 0)),
        "instance_hash": content_hash(instance),
        "tasks": len(instance.tasks),
        "devices": len(instance.devices),
        "experiments": len({t.experiment_id for t in instance.tasks}),
        "work": work,
        "capacity": capacity,
        "utilization": work / capacity,
        "window_width": width,
        "reference_validation": reference_report.model_dump(mode="json"),
        "alternate_validation": alternate_report.model_dump(mode="json"),
    }
    if evidence != checks or not reference_report.passed or not alternate_report.passed:
        raise ValueError(f"{scale} evidence mismatch")
    saved_base = read_json(cases, f"{scale}-base.json")
    if (
        set(saved_base) != {"status", "plan", "reasons"}
        or saved_base["status"] != "OPTIMAL"
        or saved_base["reasons"] != []
    ):
        raise ValueError("invalid base status")
    base = Plan.model_validate(saved_base["plan"])
    if not validate(instance, base).passed:
        raise ValueError("invalid base")
    common = Case(
        case_id=scale,
        experiment="e1",
        scale=scale,
        seed=0,
        repeat=0,
        factor="method",
        factor_value="default",
        severity="none",
        slot_minutes=5,
        instance=instance,
        base=None,
        events=[],
        context=None,
        params=ReplanParams(),
    )
    plan_hashes: dict[str, str | None] = {}
    for method in ("cp_sat", "edd"):
        data = read_json(methods, f"{scale}-{method}.json")
        case, row = check_record(data)
        plan_hashes[method] = (
            content_hash(Plan.model_validate(data["result"]["plan"]))
            if data["result"]["plan"]
            else None
        )
        if (
            case != common
            or row.method != method
            or row.valid is not True
            or row.status != "ok"
            or row.source != "offline"
        ):
            raise ValueError("e1 case mismatch")
    event_hashes = {}
    for level in LEVELS:
        event = event_for(instance, base, width, level)
        case = _post(
            common.model_copy(
                update={
                    "case_id": f"{scale}-{level}",
                    "experiment": "e2",
                    "severity": level,
                    "base": base,
                }
            ),
            event,
        )
        gate = read_json(methods, f"{scale}-{level}-gate.json")
        hit, waiting = direct_affected(base, instance, event)
        left = width if event.start < 2 * width else 2 * width + 1
        witness = (alternate if left == width else reference).model_copy(
            update={"parent_id": base.id}
        )
        report = validate(case.instance, witness, base=base, context=case.context)
        expected_gate = {
            "event": event.model_dump(mode="json"),
            "event_hash": content_hash(event),
            "direct_affected": hit,
            "waiting": waiting,
            "recovery": witness.model_dump(mode="json"),
            "validation": report.model_dump(mode="json"),
        }
        if gate != expected_gate or not report.passed:
            raise ValueError(f"{scale} {level} gate mismatch")
        for method in ("b2", "b3", "m"):
            data = read_json(methods, f"{scale}-{level}-{method}.json")
            actual_case, row = check_record(data)
            plan_hashes[f"{level}-{method}"] = (
                content_hash(Plan.model_validate(data["result"]["plan"]))
                if data["result"]["plan"]
                else None
            )
            if (
                actual_case != case
                or row.method != method
                or row.valid is not True
                or row.status != "ok"
                or row.source != "offline"
            ):
                raise ValueError(f"{scale} {level} {method} case mismatch")
        event_hashes[level] = content_hash(event)
    return {
        "instance": content_hash(instance),
        "base": content_hash(base),
        "reference": content_hash(reference),
        "alternate": content_hash(alternate),
        "events": event_hashes,
        "method_plans": plan_hashes,
        "instance_reconstructed_bytes_equal": True,
        "valid_b2_m_pairs": len(event_hashes),
    }


def audit(root: Path, cases: Path, methods: Path) -> dict[str, Any]:
    """Check explicit ArtifactStore runs, raising on missing or inconsistent evidence."""
    cases, case_manifest = open_run(root, cases, "construct")
    methods, methods_manifest = open_run(root, methods, "methods")
    check_provenance(root, cases, methods)
    results = {scale: check_scale(cases, methods, scale) for scale in SCALES}
    raw = {
        str(path / name): digest(path / name)
        for path, kind in ((cases, "construct"), (methods, "methods"))
        for name in sorted(expected_outputs(kind))
    }
    return {
        "pilot_cases_run": str(cases),
        "pilot_methods_run": str(methods),
        "manifest_sha256": {str(cases): case_manifest, str(methods): methods_manifest},
        "raw_sha256": raw,
        "semantic_hashes": results,
        "method_records": 33,
        "events": 9,
        "valid_b2_m_pairs": sum(result["valid_b2_m_pairs"] for result in results.values()),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot-cases-run", required=True, type=Path)
    parser.add_argument("--pilot-methods-run", required=True, type=Path)
    args = parser.parse_args()
    result = audit(Path("artifacts"), args.pilot_cases_run, args.pilot_methods_run)
    run = ArtifactStore().new_run(
        "experiment",
        "e1-e2-calibration-audit",
        "replay",
        command=" ".join(sys.argv),
        config="audit: historical-pilot\n",
        seeds=[0],
    )
    run.write_json("report.json", result)
    run.finish("completed", outputs=["report.json"])
    print(run.dir)


if __name__ == "__main__":
    main()
