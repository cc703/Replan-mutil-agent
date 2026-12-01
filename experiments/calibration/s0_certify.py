"""Initial-schedule certification primitives for S0 calibration."""

from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from scheduler_core.models import Instance, Plan
from scheduler_core.solve_initial import solve_initial_detailed
from scheduler_core.validate import validate


def certify_baseline(
    instance: Instance, witnesses: list[Plan], seed: int, deadline: datetime
) -> dict[str, Any]:
    """Run one fixed-parameter initial solve if its full budget remains.

    The independently validated construction witnesses are used only to flag a
    contradictory INFEASIBLE result; they are never passed to the solver.
    """
    if datetime.now(timezone.utc) + timedelta(seconds=10) > deadline:
        return {"status": "BUDGET_EXHAUSTED", "result": None, "validation": None}
    result = solve_initial_detailed(instance, time_limit_s=10, num_workers=8, seed=seed)
    result_data = asdict(result)
    if result.plan is not None:
        result_data["plan"] = result.plan.model_dump(mode="json")
    if result.status == "INFEASIBLE" and len(witnesses) >= 2:
        reports = [validate(instance, item) for item in witnesses[:2]]
        if all(report.passed for report in reports):
            return {
                "status": "INFEASIBLE_WITNESS_CONFLICT",
                "result": result_data,
                "validation": [report.model_dump(mode="json") for report in reports],
            }
    if result.status not in ("OPTIMAL", "FEASIBLE") or result.plan is None:
        return {"status": result.status, "result": result_data, "validation": None}
    report = validate(instance, result.plan)
    return {
        "status": "certified" if report.passed else "INVALID_BASELINE",
        "result": result_data,
        "validation": report.model_dump(mode="json"),
    }


def certify(
    cases_run: Path, root: Path | None = None, *, reuse_baselines_run: Path | None = None
) -> Path:
    """Certify all registered cells, inheriting the build's wall-clock deadline."""
    import hashlib
    import json

    from experiments.calibration.s0_config import case_id, parse_config, preregistered
    from experiments.calibration.s0_events import certify_event
    from experiments.calibration.s0_schema import S0CaseRecord
    from experiments.contracts import Case, MethodResult
    from scheduler_core.io.artifacts import ArtifactStore, Run
    from scheduler_core.models import ReplanParams
    from simulator.log import content_hash

    cases_run = cases_run.absolute()
    root = (root or cases_run.parents[3]).absolute()
    source = Run(root, cases_run).manifest
    if source.name != "p8-calibration-s0" or source.status not in ("completed", "partial"):
        raise ValueError("invalid build manifest")
    raw = (cases_run / "config.yaml").read_bytes()
    config = parse_config(raw)
    index_path = cases_run / "cases/index.json"
    if "cases/index.json" not in source.outputs:
        raise ValueError("build index not registered")
    index = json.loads(index_path.read_bytes())
    cells = preregistered(config)
    if index.get("schema_version") != 1 or len(index.get("cases", [])) != len(cells):
        raise ValueError("incomplete build index")
    links = index["cases"]
    expected = [case_id(s, seed, g) for g, s, seed in cells]
    if [item["case_id"] for item in links] != expected:
        raise ValueError("build index identities or order differ")
    records = []
    for link, (gradient, scale, seed) in zip(links, cells, strict=True):
        relative = link["path"]
        if relative != f"cases/{link['case_id']}.json" or relative not in source.outputs:
            raise ValueError("unexpected case path")
        data = (cases_run / relative).read_bytes()
        if hashlib.sha256(data).hexdigest() != link["sha256"]:
            raise ValueError("case hash mismatch")
        record = S0CaseRecord.model_validate_json(data)
        if record.case_id != link["case_id"] or record.status != link["status"]:
            raise ValueError("case identity mismatch")
        if (record.gradient, record.scale, record.seed) != (gradient, scale, seed):
            raise ValueError("case coordinates mismatch")
        if record.instance is not None and content_hash(record.instance) != record.instance_sha256:
            raise ValueError("instance hash mismatch")
        records.append(record)

    def digest(path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()

    inputs = [cases_run.relative_to(root).as_posix()]
    metadata = {
        "cases_manifest_sha256": digest(cases_run / "manifest.json"),
        "cases_index_sha256": digest(index_path),
        "budget_started_at": source.started_at.isoformat(),
    }
    reused: dict[str, dict[str, Any]] = {}
    reused_hashes: dict[str, str] = {}
    if reuse_baselines_run is not None:
        previous = reuse_baselines_run.absolute()
        previous_manifest = Run(root, previous).manifest
        if (
            previous_manifest.kind != "experiment"
            or previous_manifest.name != "p8-calibration-s0-certify"
            or previous_manifest.status != "failed"
            or previous_manifest.config_sha256 != source.config_sha256
            or any(previous_manifest.metadata.get(key) != value for key, value in metadata.items())
            or inputs[0] not in previous_manifest.inputs
        ):
            raise ValueError("reused run provenance mismatch")
        for record in records:
            relative = f"certified/{record.case_id}-baseline.json"
            if relative not in previous_manifest.outputs:
                continue
            baseline = json.loads((previous / relative).read_bytes())
            result = baseline.get("result")
            if baseline.get("status") in ("BUDGET_EXHAUSTED", "NOT_RUN") and result is None:
                continue
            if record.instance is None or not isinstance(result, dict):
                raise ValueError("invalid reused baseline")
            solver_status = result.get("status")
            if solver_status in ("OPTIMAL", "FEASIBLE"):
                plan = Plan.model_validate(result.get("plan"))
                report = validate(record.instance, plan)
                if (
                    not report.passed
                    or baseline.get("status") != "certified"
                    or baseline.get("validation") != report.model_dump(mode="json")
                ):
                    raise ValueError("reused baseline validation mismatch")
            elif (
                solver_status not in ("INFEASIBLE", "UNKNOWN", "MODEL_INVALID")
                or result.get("plan") is not None
            ):
                raise ValueError("invalid reused solver status")
            reused[record.case_id] = baseline
            reused_hashes[record.case_id] = digest(previous / relative)
        inputs.append(previous.relative_to(root).as_posix())
        metadata["reuse_baselines_manifest_sha256"] = digest(previous / "manifest.json")
    run = ArtifactStore(root).new_run(
        "experiment",
        "p8-calibration-s0-certify",
        "certify",
        config=raw,
        seeds=config.seeds,
        inputs=inputs,
        metadata=metadata,
    )
    deadline = source.started_at + timedelta(minutes=config.max_wall_minutes)
    outputs: list[str] = []

    def save(path: str, obj: Any) -> dict[str, str]:
        saved = run.write_json(path, obj)
        outputs.append(path)
        return {"path": path, "sha256": digest(saved)}

    results: list[dict[str, Any]] = []
    method_cases = []
    try:
        for record in records:
            entry: dict[str, Any] = {
                "case_id": record.case_id,
                "gradient": record.gradient,
                "scale": record.scale,
                "seed": record.seed,
                "source_instance_sha256": record.instance_sha256,
                "status": record.status,
                "reason": record.reason,
                "baseline": {"status": "NOT_RUN", "path": None, "sha256": None},
                "initial_input": None,
                "events": {level: {"status": "NOT_RUN"} for level in ("light", "medium", "heavy")},
            }
            method_entry: dict[str, Any] = {
                "case_id": record.case_id,
                "initial_input": None,
                "initial_result": None,
                "events": {level: None for level in ("light", "medium", "heavy")},
            }
            results.append(entry)
            if record.gradient == "R3":
                method_cases.append(method_entry)
            if (
                record.status != "ACCEPTED"
                or record.instance is None
                or record.reference is None
                or record.alternate is None
            ):
                continue
            instance = record.instance
            baseline = reused.get(record.case_id)
            if baseline is None:
                baseline = certify_baseline(
                    instance, [record.reference, record.alternate], record.seed, deadline
                )
            entry["status"] = baseline["status"]
            evidence = save(f"certified/{record.case_id}-baseline.json", baseline)
            entry["baseline"] = {"status": baseline["status"], **evidence}
            if record.case_id in reused_hashes:
                entry["baseline"]["reused_from"] = {
                    "path": f"certified/{record.case_id}-baseline.json",
                    "sha256": reused_hashes[record.case_id],
                }
            if baseline["status"] != "certified":
                if baseline["status"] == "BUDGET_EXHAUSTED":
                    entry["events"] = {
                        level: {"status": "BUDGET_EXHAUSTED"}
                        for level in ("light", "medium", "heavy")
                    }
                continue
            plan = Plan.model_validate(baseline["result"]["plan"])
            common = Case(
                case_id=record.case_id,
                experiment="e1",
                scale=record.scale.lower(),
                seed=record.seed,
                repeat=0,
                factor="method",
                factor_value="default",
                severity="none",
                slot_minutes=instance.axis.slot_minutes,
                instance=instance,
                base=None,
                events=[],
                context=None,
                params=ReplanParams(seed=record.seed, total_budget_s=10, num_workers=8),
                metadata={
                    "source_case_id": record.case_id,
                    "source_instance_sha256": record.instance_sha256,
                },
            )
            if record.gradient == "R3":
                method_entry["initial_input"] = save(
                    f"method_inputs/{record.case_id}-initial.json", common.model_dump(mode="json")
                )
                entry["initial_input"] = method_entry["initial_input"]
                result = MethodResult(
                    status="ok",
                    plan=plan,
                    solver_status=baseline["result"]["status"],
                    gap=baseline["result"]["gap"],
                    elapsed_s=baseline["result"]["wall_seconds"],
                    reason="; ".join(baseline["result"]["reasons"]) or None,
                )
                method_entry["initial_result"] = save(
                    f"method_inputs/{record.case_id}-initial-result.json",
                    result.model_dump(mode="json"),
                )
            for level in ("light", "medium", "heavy"):
                e2 = common.model_copy(
                    update={
                        "case_id": f"{record.case_id}-{level}",
                        "experiment": "e2",
                        "severity": level,
                        "base": plan,
                    }
                )
                outcome = certify_event(
                    e2,
                    record.regions,
                    [record.reference, record.alternate],
                    level,
                    config.candidate_limit,
                    deadline=deadline,
                )
                post = outcome.pop("case", None)
                serial = {
                    key: (value.model_dump(mode="json") if hasattr(value, "model_dump") else value)
                    for key, value in outcome.items()
                }
                event_link = save(f"certified/{record.case_id}-{level}.json", serial)
                detail = {
                    key: outcome[key]
                    for key in ("status", "hit", "waiting", "scanned", "rejections")
                    if key in outcome
                }
                detail.update(event_link)
                detail["method_input"] = None
                if post is not None and record.gradient == "R3":
                    method_entry["events"][level] = save(
                        f"method_inputs/{record.case_id}-{level}.json", post.model_dump(mode="json")
                    )
                    detail["method_input"] = method_entry["events"][level]
                entry["events"][level] = detail
        method_index = save(
            "method_inputs/index.json", {"schema_version": 1, "cases": method_cases}
        )
        save("method_inputs/provenance.json", {"index_sha256": method_index["sha256"]})
        save(
            "certified/index.json",
            {
                "schema_version": 1,
                "cases": results,
                "method_inputs_index_sha256": method_index["sha256"],
            },
        )
        run.finish(
            "partial"
            if (
                source.status == "partial"
                or datetime.now(timezone.utc) >= deadline
                or any(
                    item["status"] == "BUDGET_EXHAUSTED"
                    or item["reason"] == "BUDGET_EXHAUSTED"
                    or any(
                        event["status"] == "BUDGET_EXHAUSTED" for event in item["events"].values()
                    )
                    for item in results
                )
            )
            else "completed",
            outputs=outputs,
        )
    except Exception as error:
        try:
            save(
                "certified/failure.json",
                {"error_type": type(error).__name__, "message": str(error)},
            )
            run.finish("failed", outputs=outputs)
        except Exception as finish_error:
            error.add_note(f"Unable to finalize failed run {run.dir}: {finish_error}")
        raise

    return run.dir


def main() -> None:
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases-run", type=Path, required=True)
    parser.add_argument("--reuse-baselines-run", type=Path)
    args = parser.parse_args()
    print(certify(args.cases_run, reuse_baselines_run=args.reuse_baselines_run))


if __name__ == "__main__":
    main()
