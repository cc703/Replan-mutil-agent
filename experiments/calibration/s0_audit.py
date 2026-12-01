"""Read-only checks for S0 calibration evidence; never invoke a solver."""

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, cast

from experiments.calibration.audit import pairs, reject_constant
from experiments.calibration.s0_audit_cases import check_cases as check_cases
from experiments.calibration.s0_audit_cases import check_source as check_source
from experiments.contracts import Case, MethodResult, ResultRow
from experiments.metrics import measure
from scheduler_core.io.artifacts import Run
from scheduler_core.io.paths import inside, relative_path


def digest(path: Path) -> str:
    """Hash the literal archived bytes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(run: Path, name: str) -> Any:
    """Read a safely contained, unambiguous JSON document."""
    path = run / relative_path(name)
    inside(run, path)
    return json.loads(
        path.read_text(encoding="utf-8"), object_pairs_hook=pairs, parse_constant=reject_constant
    )


def checked_file(run: Path, name: str, expected: str) -> Any:
    """Verify archived bytes before parsing them."""
    path = run / relative_path(name)
    inside(run, path)
    if digest(path) != expected:
        raise ValueError(f"hash mismatch: {path}")
    return read_json(run, name)


def check_run(root: Path, path: Path) -> Any:
    """Validate run provenance and archived configuration bytes."""
    path = path.absolute()
    manifest = Run(root.absolute(), path).manifest
    if manifest.kind != "experiment" or manifest.status not in {"completed", "partial"}:
        raise ValueError(f"unexpected run status: {path}")
    if digest(path / "config.yaml") != manifest.config_sha256:
        raise ValueError(f"configuration hash mismatch: {path}")
    files = {item.relative_to(path).as_posix() for item in path.rglob("*") if item.is_file()}
    if files != set(manifest.outputs) | {"config.yaml", "manifest.json"}:
        raise ValueError(f"run output inventory mismatch: {path}")
    for name in manifest.outputs:
        inside(path, path / relative_path(name))
    return manifest


def check_method(data: dict[str, Any]) -> tuple[Case, ResultRow]:
    """Recompute a saved row, including invalid candidate plans."""
    if set(data) != {"case", "result", "row"}:
        raise ValueError("unexpected method record fields")
    case = Case.model_validate(data["case"])
    result = MethodResult.model_validate(data["result"])
    row = ResultRow.model_validate(data["row"])
    if row.source != "offline" or measure(case, row.method, result, source="offline") != row:
        raise ValueError(f"method row mismatch: {case.case_id}/{row.method}")
    return case, row


def method_pairs(
    rows: list[ResultRow], expected_cases: set[str], eligible: set[str] | None = None
) -> dict[str, Any]:
    """Report every B2/M comparison, including missing and invalid sides."""
    groups: dict[str, dict[str, ResultRow]] = {}
    for row in rows:
        if row.experiment != "e2" or row.method not in {"b2", "m"}:
            continue
        group = groups.setdefault(row.case_id, {})
        if row.method in group:
            raise ValueError(f"duplicate method row: {row.case_id}/{row.method}")
        group[row.method] = row
    if set(groups) - expected_cases:
        raise ValueError("unexpected pair case")
    for case_id in expected_cases:
        groups.setdefault(case_id, {})
    comparisons: list[dict[str, Any]] = []
    for case_id, group in sorted(groups.items()):
        left, right = group.get("b2"), group.get("m")
        reason = None
        if eligible is not None and case_id not in eligible:
            reason = "event_not_certified"
        elif left is None or right is None:
            reason = "missing_method"
        elif left.input_sha256 != right.input_sha256 or left.event_sha256 != right.event_sha256:
            raise ValueError(f"pair input or event mismatch: {case_id}")
        elif left.valid is not True or right.valid is not True:
            reason = "invalid_or_missing_plan"
        comparisons.append({"case_id": case_id, "paired": reason is None, "reason": reason})
    return {
        "comparisons": comparisons,
        "denominator": len(comparisons),
        "valid_pairs": sum(1 for item in comparisons if item["paired"]),
    }


def check_event_order(
    pre: Case, source: dict[str, Any], severity: str, data: dict[str, Any]
) -> None:
    """Independently enumerate candidates and verify the frozen first witness."""
    from itertools import combinations
    from experiments.cases import _post
    from experiments.events import direct_affected
    from scheduler_core.models import DeviceOutage, Plan
    from scheduler_core.validate import validate

    assert pre.base is not None
    windows: set[tuple[str, int, int]] = set()
    for region in source["regions"]:
        device, left, right = region["device_id"], region["start"], region["end"]
        points = {left, right}
        for assignment in pre.base.assignments.values():
            if assignment.device_id == device:
                points.update(
                    value
                    for value in (assignment.start, assignment.end, assignment.start + 1)
                    if left <= value <= right
                )
        windows.update((device, a, b) for a, b in combinations(sorted(points), 2))
    ordered = sorted(windows, key=lambda x: (x[2] - x[1], *x))[:50000]
    attempts: list[dict[str, Any]] = []
    for number, (device, start, end) in enumerate(ordered, 1):
        event = DeviceOutage(type="DEVICE_OUTAGE", device_id=device, start=start, end=end)
        hit, waiting = direct_affected(pre.base, pre.instance, event)
        classified = hit > 0 and (
            (severity == "light" and 100 * hit < 10 * waiting)
            or (severity == "medium" and 10 * waiting <= 100 * hit <= 30 * waiting)
            or (severity == "heavy" and 100 * hit > 30 * waiting)
        )
        if not classified:
            continue
        post = _post(pre, event)
        for raw in (source["reference"], source["alternate"]):
            witness = Plan.model_validate(raw).model_copy(update={"parent_id": pre.base.id})
            report = validate(post.instance, witness, base=pre.base, context=post.context)
            if report.passed:
                if (
                    data["event"] != event.model_dump(mode="json")
                    or data["witness"] != witness.model_dump(mode="json")
                    or data["scanned"] != number
                    or data["attempts"] != attempts
                    or data["rejections"] != len(attempts)
                ):
                    raise ValueError(f"first event mismatch: {pre.case_id}")
                return
            attempts.append(
                {
                    "event": event.model_dump(mode="json"),
                    "witness_id": witness.id,
                    "validation": report.model_dump(mode="json"),
                }
            )
    raise ValueError(f"certified event not found: {pre.case_id}")


def check_certified(
    run: Path, index: dict[str, Any], records: dict[str, dict[str, Any]]
) -> tuple[list[str], dict[str, Any]]:
    """Verify baseline and event evidence for every registered case."""
    from experiments.events import direct_affected
    from scheduler_core.models import DeviceOutage, Plan
    from scheduler_core.validate import validate

    if index.get("schema_version") != 1:
        raise ValueError("unexpected certified index version")
    seen: set[str] = set()
    expected_pairs: list[str] = []
    summary: dict[str, Any] = {}
    for link in index["cases"]:
        cid = link["case_id"]
        if cid in seen or cid not in records:
            raise ValueError(f"duplicate or unexpected certification: {cid}")
        seen.add(cid)
        source = records[cid]
        if (
            any(link[k] != source[k] for k in ("gradient", "scale", "seed"))
            or link["source_instance_sha256"] != source["instance_sha256"]
        ):
            raise ValueError(f"certification source mismatch: {cid}")
        baseline_link = link["baseline"]
        baseline = None
        if baseline_link["path"] is not None:
            data = checked_file(run, baseline_link["path"], baseline_link["sha256"])
            if data["status"] != baseline_link["status"]:
                raise ValueError(f"baseline status mismatch: {cid}")
            result = data.get("result")
            if result and result.get("plan") is not None:
                from scheduler_core.models import Instance

                baseline = Plan.model_validate(result["plan"])
                report = validate(Instance.model_validate(source["instance"]), baseline)
                if data.get("validation") != report.model_dump(mode="json"):
                    raise ValueError(f"baseline validation mismatch: {cid}")
        success = 0
        for severity, event_link in link["events"].items():
            if severity not in {"light", "medium", "heavy"}:
                raise ValueError(f"unknown severity: {cid}/{severity}")
            if event_link.get("path") is None:
                continue
            event_data = checked_file(run, event_link["path"], event_link["sha256"])
            if event_data["status"] != event_link["status"]:
                raise ValueError(f"event status mismatch: {cid}/{severity}")
            if event_link["status"] != "certified":
                continue
            from experiments.cases import _post
            from scheduler_core.models import Instance, ReplanParams

            event = DeviceOutage.model_validate(event_data["event"])
            witness = Plan.model_validate(event_data["witness"])
            if baseline is None:
                raise ValueError(f"missing baseline: {cid}/{severity}")
            original = Instance.model_validate(source["instance"])
            pre = Case(
                case_id=f"{cid}-{severity}",
                experiment="e2",
                scale=source["scale"].lower(),
                seed=source["seed"],
                repeat=0,
                factor="method",
                factor_value="default",
                severity=severity,
                slot_minutes=original.axis.slot_minutes,
                instance=original,
                base=baseline,
                events=[],
                context=None,
                params=ReplanParams(seed=source["seed"], total_budget_s=10, num_workers=8),
                metadata={
                    "source_case_id": cid,
                    "source_instance_sha256": source["instance_sha256"],
                },
            )
            check_event_order(pre, source, severity, event_data)
            case = _post(pre, event)
            input_link = event_link.get("method_input")
            if (
                input_link is not None
                and Case.model_validate(checked_file(run, input_link["path"], input_link["sha256"]))
                != case
            ):
                raise ValueError(f"event input mismatch: {cid}/{severity}")

            hits = direct_affected(baseline, Instance.model_validate(source["instance"]), event)
            count, waiting = hits
            valid_level = count > 0 and (
                (severity == "light" and 100 * count < 10 * waiting)
                or (severity == "medium" and 10 * waiting <= 100 * count <= 30 * waiting)
                or (severity == "heavy" and 100 * count > 30 * waiting)
            )
            report = validate(case.instance, witness, base=baseline, context=case.context)
            if (
                hits != (event_link["hit"], event_link["waiting"])
                or not valid_level
                or not report.passed
                or event_data["validation"] != report.model_dump(mode="json")
            ):
                raise ValueError(f"event evidence mismatch: {cid}/{severity}")
            success += 1
            if source["gradient"] == "R3":
                expected_pairs.append(case.case_id)
        if set(link["events"]) != {"light", "medium", "heavy"}:
            raise ValueError(f"missing severity: {cid}")
        summary[cid] = {"baseline": baseline_link["status"], "events": success}
    if seen != set(records):
        raise ValueError(f"missing certifications: {sorted(set(records) - seen)}")
    return expected_pairs, summary


def check_source_link(run: Path, record: dict[str, Any]) -> dict[str, Any]:
    """Verify the byte and semantic source links against the generated donor."""
    link = record["provenance"]["source"]
    source_data = checked_file(run, link["path"], link["sha256"])
    check_source(record, source_data)
    if link["semantic_sha256"] != record["source_instance_sha256"]:
        raise ValueError(f"source link mismatch: {record['case_id']}")
    return cast(dict[str, Any], source_data)


def audit_build(root: Path, run: Path) -> dict[str, Any]:
    """Audit a build run and preserve all registered cells in the report."""
    from experiments.calibration.s0_config import parse_config
    from experiments.calibration.s0_report import coverage
    from scheduler_core.generation.params import GeneratorParams
    from scheduler_core.generation.resources import selected
    from scheduler_core.generation.rng import streams
    from scheduler_core.generation.timing import closed_windows
    from scheduler_core.models import Instance

    manifest = check_run(root, run)
    if manifest.name != "p8-calibration-s0":
        raise ValueError("unexpected build run name")
    parse_config((run / "config.yaml").read_bytes())
    index = read_json(run, "cases/index.json")
    records = check_cases(run, index)
    for record in records.values():
        source_data = check_source_link(run, record)
        if record["instance"] is None or record["gradient"] not in {"R2", "R3"}:
            continue
        source = Instance.model_validate(source_data)
        instance = Instance.model_validate(record["instance"])
        indices = selected(
            len(source.devices),
            GeneratorParams().closed_calendar_fraction,
            streams(record["seed"])["calendars"],
        )
        devices = {source.devices[i].id for i in indices}
        if closed_windows(source.axis.horizon_slots, source.devices, devices) != [
            w for w in source.blocked if w.kind == "CLOSED"
        ]:
            raise ValueError("original periodic calendar mismatch")
        expected = closed_windows(instance.axis.horizon_slots, source.devices, devices)
        if not all(w in instance.blocked for w in expected):
            raise ValueError(f"extended periodic calendar mismatch: {record['case_id']}")
    for diagnostic in index["diagnostics"]:
        if diagnostic["status"] == "completed":
            checked_file(run, diagnostic["path"], diagnostic["sha256"])
    return {
        "run": str(run),
        "manifest_sha256": digest(run / "manifest.json"),
        "status": manifest.status,
        "coverage": coverage(records),
    }


def check_reused_baselines(root: Path, cases: Path, run: Path, index: dict[str, Any]) -> None:
    """Bind reused baselines to the failed predecessor without re-solving."""
    manifest = Run(root.absolute(), run.absolute()).manifest
    links = [entry["baseline"] for entry in index["cases"] if entry["baseline"].get("reused_from")]
    previous_hash = manifest.metadata.get("reuse_baselines_manifest_sha256")
    case_input = cases.absolute().relative_to(root.absolute()).as_posix()
    if previous_hash is None:
        if links or manifest.inputs != [case_input]:
            raise ValueError("invalid certification input or reused baseline")
        return
    if len(manifest.inputs) != 2 or manifest.inputs[0] != case_input:
        raise ValueError("missing predecessor run input")
    previous = root / relative_path(manifest.inputs[1])
    inside(root, previous)
    prior = Run(root.absolute(), previous.absolute()).manifest
    if prior.name != "p8-calibration-s0-certify" or prior.status != "failed":
        raise ValueError("unexpected predecessor status")
    if digest(previous / "manifest.json") != previous_hash:
        raise ValueError("predecessor manifest hash mismatch")
    if (
        prior.inputs != [case_input]
        or prior.metadata.get("cases_manifest_sha256") != digest(cases / "manifest.json")
        or prior.metadata.get("cases_index_sha256") != digest(cases / "cases/index.json")
        or prior.metadata.get("budget_started_at") != manifest.metadata.get("budget_started_at")
        or (previous / "config.yaml").read_bytes() != (run / "config.yaml").read_bytes()
        or digest(previous / "config.yaml") != prior.config_sha256
    ):
        raise ValueError("predecessor provenance mismatch")
    old_paths = {
        name
        for name in prior.outputs
        if name.startswith("certified/")
        and name.endswith("-baseline.json")
        and read_json(previous, name).get("result") is not None
    }
    linked_paths = [link["reused_from"]["path"] for link in links]
    if len(linked_paths) != len(set(linked_paths)) or set(linked_paths) != old_paths:
        raise ValueError("reused baseline coverage mismatch")
    for link in links:
        old = link["reused_from"]
        if old["path"] not in prior.outputs or old["path"] != link["path"]:
            raise ValueError("predecessor baseline path mismatch")
        checked_file(previous, old["path"], old["sha256"])
        if digest(run / link["path"]) != old["sha256"] or link["sha256"] != old["sha256"]:
            raise ValueError("reused baseline bytes mismatch")


def check_initial_result(
    run: Path, baseline_link: dict[str, Any], first: dict[str, Any] | None
) -> None:
    """Bind the isolated first result to the archived real baseline."""
    if baseline_link["status"] != "certified":
        if first is not None:
            raise ValueError("initial result without certified baseline")
        return
    if first is None or baseline_link.get("path") is None:
        raise ValueError("missing certified initial result")
    baseline = checked_file(run, baseline_link["path"], baseline_link["sha256"])
    result = baseline["result"]
    if baseline["status"] != "certified" or result["status"] not in ("OPTIMAL", "FEASIBLE"):
        raise ValueError("invalid certified baseline status")
    expected = MethodResult(
        status="ok",
        plan=result["plan"],
        solver_status=result["status"],
        gap=result["gap"],
        elapsed_s=result["wall_seconds"],
        reason="; ".join(result["reasons"]) or None,
    )
    actual = MethodResult.model_validate(checked_file(run, first["path"], first["sha256"]))
    if actual != expected:
        raise ValueError("isolated initial result mismatch")


def audit_certification(
    root: Path, cases: Path, run: Path, records: dict[str, Any]
) -> dict[str, Any]:
    """Check certification links and separately archived method inputs."""
    manifest = check_run(root, run)
    if manifest.name != "p8-calibration-s0-certify":
        raise ValueError("unexpected certification run")
    if (run / "config.yaml").read_bytes() != (cases / "config.yaml").read_bytes():
        raise ValueError("certification config mismatch")
    from datetime import datetime

    started = Run(root.absolute(), cases.absolute()).manifest.started_at
    budget_start = manifest.metadata.get("budget_started_at")
    if not isinstance(budget_start, str) or datetime.fromisoformat(budget_start) != started:
        raise ValueError("budget origin mismatch")
    if manifest.metadata.get("cases_manifest_sha256") != digest(cases / "manifest.json"):
        raise ValueError("cases manifest link mismatch")
    if manifest.metadata.get("cases_index_sha256") != digest(cases / "cases/index.json"):
        raise ValueError("cases index link mismatch")
    index = read_json(run, "certified/index.json")
    check_reused_baselines(root, cases, run, index)
    input_hash = digest(run / "method_inputs/index.json")
    if (
        index.get("method_inputs_index_sha256") != input_hash
        or read_json(run, "method_inputs/provenance.json").get("index_sha256") != input_hash
    ):
        raise ValueError("method inputs index mismatch")
    inputs = read_json(run, "method_inputs/index.json")
    source_links = {entry["case_id"]: entry for entry in index["cases"]}
    r3 = {cid for cid, record in records.items() if record["gradient"] == "R3"}
    if (
        inputs.get("schema_version") != 1
        or {item["case_id"] for item in inputs["cases"]} != r3
        or len(inputs["cases"]) != len(r3)
    ):
        raise ValueError("method inputs coverage mismatch")
    for item in inputs["cases"]:
        entry = source_links[item["case_id"]]
        if item["initial_input"] != entry["initial_input"]:
            raise ValueError("initial input link mismatch")
        check_initial_result(run, entry["baseline"], item["initial_result"])
        for level in ("light", "medium", "heavy"):
            if item["events"][level] != entry["events"][level].get("method_input"):
                raise ValueError("event input link mismatch")
    from experiments.calibration.s0_report import certified_coverage

    eligible, summary = check_certified(run, index, records)
    expected = [
        f"{cid}-{severity}" for cid in sorted(r3) for severity in ("light", "medium", "heavy")
    ]
    return {
        "expected_pairs": expected,
        "eligible_pairs": eligible,
        "coverage": certified_coverage(records, summary),
    }


def audit_methods(
    root: Path, certified: Path, run: Path, expected: list[str], eligible: list[str]
) -> dict[str, Any]:
    """Recompute each method row and retain missing comparisons."""
    manifest = check_run(root, run)
    if manifest.name != "p8-calibration-s0-methods":
        raise ValueError("unexpected methods run")
    if manifest.inputs != [certified.absolute().relative_to(root.absolute()).as_posix()]:
        raise ValueError("methods run input mismatch")
    if manifest.metadata.get("budget_started_at") != Run(
        root.absolute(), certified.absolute()
    ).manifest.metadata.get("budget_started_at"):
        raise ValueError("methods budget origin mismatch")
    if (run / "config.yaml").read_bytes() != (certified / "config.yaml").read_bytes():
        raise ValueError("methods config mismatch")
    if manifest.metadata.get("certified_manifest_sha256") != digest(certified / "manifest.json"):
        raise ValueError("certification manifest link mismatch")
    if manifest.metadata.get("method_inputs_index_sha256") != digest(
        certified / "method_inputs/index.json"
    ):
        raise ValueError("method inputs link mismatch")
    index = read_json(run, "methods/index.json")
    if index.get("schema_version") != 1:
        raise ValueError("unexpected methods index version")
    inputs = read_json(certified, "method_inputs/index.json")
    registered: dict[tuple[str, str], tuple[Case, dict[str, Any] | None]] = {}
    for item in inputs["cases"]:
        initial = item["initial_input"]
        if initial is None:
            continue
        case = Case.model_validate(checked_file(certified, initial["path"], initial["sha256"]))
        first = item["initial_result"]
        result_data = checked_file(certified, first["path"], first["sha256"])
        for method in ("cp_sat", "edd"):
            registered[(case.case_id, method)] = (case, result_data if method == "cp_sat" else None)
        for link in item["events"].values():
            if link is None:
                continue
            event_case = Case.model_validate(checked_file(certified, link["path"], link["sha256"]))
            for method in ("b2", "b3", "m"):
                registered[(event_case.case_id, method)] = (event_case, None)
    rows: list[ResultRow] = []
    seen: set[tuple[str, str]] = set()
    for link in index["rows"]:
        data = checked_file(run, link["path"], link["sha256"])
        case, row = check_method(data)
        key = (case.case_id, row.method)
        if key not in registered or case != registered[key][0]:
            raise ValueError(f"method input mismatch: {key}")
        if registered[key][1] is not None and MethodResult.model_validate(
            data["result"]
        ) != MethodResult.model_validate(registered[key][1]):
            raise ValueError(f"initial solver result mismatch: {key}")
        if key in seen:
            raise ValueError(f"duplicate method: {key}")
        seen.add(key)
        for field in (
            "case_id",
            "experiment",
            "severity",
            "method",
            "status",
            "input_sha256",
            "event_sha256",
        ):
            if link[field] != getattr(row, field):
                raise ValueError(f"method link mismatch: {key}/{field}")
        if (
            link["gradient"] != "R3"
            or case.metadata.get("source_case_id") != link["source_case_id"]
        ):
            raise ValueError(f"method source mismatch: {key}")
        rows.append(row)
    if seen != set(registered):
        raise ValueError(f"missing method rows: {sorted(set(registered) - seen)}")
    return {"rows": len(rows), "pairs": method_pairs(rows, set(expected), set(eligible))}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases-run", required=True, type=Path)
    parser.add_argument("--certified-run", type=Path)
    parser.add_argument("--methods-run", type=Path)
    args = parser.parse_args()
    root = Path("artifacts")
    result = audit_build(root, args.cases_run)
    if args.methods_run and not args.certified_run:
        raise ValueError("methods require certification run")
    if args.certified_run:
        records = check_cases(args.cases_run, read_json(args.cases_run, "cases/index.json"))
        certified = audit_certification(root, args.cases_run, args.certified_run, records)
        result["certification"] = certified
        if args.methods_run:
            result["methods"] = audit_methods(
                root,
                args.certified_run,
                args.methods_run,
                certified["expected_pairs"],
                certified["eligible_pairs"],
            )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
