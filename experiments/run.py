"""Run paired scheduling experiments and write reproducible ArtifactStore records."""

import argparse
import csv
from importlib.metadata import version
import json
from pathlib import Path
import platform
import shlex
import sys
from typing import Literal

from scheduler_core.io import ArtifactError, ArtifactStore, Run
from scheduler_core.validate import validate
from simulator.log import canonical_json

from .cases import build_cases, variants
from .config import ExperimentConfig, parse_config
from .contracts import Case, MethodResult, ResultRow
from .methods import execute_method
from .metrics import measure
from .online import OnlineSession, run_online
from .reporting import render
from .rolling import run_rolling

_REPO = Path(__file__).resolve().parents[1]
_SOURCE = Literal["offline", "online", "stub"]
_BASELINES = {"b1a", "b1b", "b1c"}
_EXCLUSIONS = {"online_scale_excluded", "not_in_online_subset"}


def _evaluate(
    case: Case, method: str, config: ExperimentConfig, session: OnlineSession
) -> tuple[MethodResult, _SOURCE]:
    if method in _BASELINES:
        if case.scale == "l":
            return MethodResult(
                status="skipped", plan=None, reason="online_scale_excluded"
            ), "online"
        if config.online.sample_seeds and case.seed not in config.online.sample_seeds:
            return MethodResult(
                status="skipped", plan=None, reason="not_in_online_subset"
            ), "online"
    if case.failure:
        return MethodResult(status="skipped", plan=None, reason=case.failure), "offline"
    if method in _BASELINES:
        if not config.online_enabled or not config.online.authorized:
            return MethodResult(
                status="skipped", plan=None, reason="online_not_authorized"
            ), "online"
        return run_online(case, method, config, session=session), "online"
    if case.experiment == "e3":
        return run_rolling(case, method, config, execute=execute_method), "offline"
    return execute_method(case, method, config), "offline"


def _capture(
    run: Run, key: str, case: Case, method: str, result: MethodResult, outputs: list[str]
) -> MethodResult:
    prefix = f"raw/cases/{key}/{method}"
    extras = {**result.extras, "case_metadata": case.metadata}
    log = extras.pop("simulation_log", None)
    if isinstance(log, str):
        relative = f"{prefix}-events.jsonl"
        run.path(relative).write_bytes(log.encode("utf-8"))
        outputs.append(relative)
        extras["simulation_log_path"] = relative
    if result.plan is not None:
        relative = f"{prefix}-plan.json"
        run.path(relative).write_text(canonical_json(result.plan) + "\n", encoding="utf-8")
        outputs.append(relative)
        if case.experiment != "e3":
            report = validate(case.instance, result.plan, base=case.base, context=case.context)
            relative = f"{prefix}-validation.json"
            run.write_json(relative, report.model_dump(mode="json"))
            outputs.append(relative)
    return result.model_copy(update={"extras": extras})


def _csv(run: Run, rows: list[ResultRow]) -> str:
    relative = "raw/results.csv"
    with run.path(relative).open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=list(ResultRow.model_fields))
        writer.writeheader()
        writer.writerows(row.model_dump(mode="json") for row in rows)
    return relative


def _finish_status(
    rows: list[ResultRow], config: ExperimentConfig
) -> Literal["completed", "partial"]:
    if any(
        row.status == "error" or (row.status == "skipped" and row.reason not in _EXCLUSIONS)
        for row in rows
    ):
        return "partial"
    if config.mode == "smoke" and not all(
        any(row.experiment == experiment and row.valid is True for row in rows)
        for experiment in config.experiments
    ):
        return "partial"
    return "completed"


def run_experiment(
    config: ExperimentConfig, source: bytes, store: ArtifactStore, *, command: str
) -> Run:
    """Execute the configured matrix; record no-plan and invalid attempts as data."""
    run = store.new_run(
        "experiment",
        config.name,
        config.mode,
        command=command,
        config=source,
        seeds=config.seeds,
        versions={
            "numpy": version("numpy"),
            "ortools": version("ortools"),
            "matplotlib": version("matplotlib"),
            "platform": platform.platform(),
        },
        metadata={
            "mode": config.mode,
            "schema": config.schema_version,
            "online_enabled": config.online_enabled,
            "costs_path": "raw/costs.json",
            "baseline_catalog": config.baseline.catalog_path,
        },
    )
    outputs: list[str] = []
    rows: list[ResultRow] = []
    session = OnlineSession(config.online)
    try:
        for number, case in enumerate(build_cases(config), start=1):
            key = f"{case.experiment}-{number:06d}"
            relative = f"raw/cases/{key}/input.json"
            run.path(relative).write_text(canonical_json(case) + "\n", encoding="utf-8")
            outputs.append(relative)
            for method in config.methods[case.experiment]:
                result, origin = _evaluate(case, method, config, session)
                result = _capture(run, key, case, method, result, outputs)
                rows.append(measure(case, method, result, source=origin))
        if not rows:
            raise ValueError("experiment configuration produced no attempts")
        outputs.append(_csv(run, rows))
        run.write_json("raw/costs.json", session.cost_summary())
        outputs.append("raw/costs.json")
        outputs.extend(render(rows, run, config))
        status = _finish_status(rows, config)
        valid = {
            experiment: sum(row.experiment == experiment and row.valid is True for row in rows)
            for experiment in config.experiments
        }
        run.write_json(
            "summary.json",
            {
                "status": status,
                "attempts": len(rows),
                "valid_by_experiment": valid,
                "online_coverage": "enabled" if config.online_enabled else "excluded_offline",
                "mode": config.mode,
            },
        )
        outputs.append("summary.json")
        run.finish(status, outputs=outputs)
    except (Exception, KeyboardInterrupt) as error:
        try:
            if session.calls and "raw/costs.json" not in outputs:
                run.write_json("raw/costs.json", session.cost_summary())
                outputs.append("raw/costs.json")
            run.write_json("raw/failure.json", {"error_type": type(error).__name__})
            run.finish("failed", outputs=[*outputs, "raw/failure.json"])
        except (ArtifactError, OSError, ValueError):
            print("Could not finalize the failed run manifest.", file=sys.stderr)
        print(f"Failed run: {run.dir}", file=sys.stderr)
        raise
    return run


def matrix_size(config: ExperimentConfig) -> dict[str, int]:
    """Count planned cases without generating instances or opening a service."""
    cells = (
        len(config.scales)
        * len(config.utilizations)
        * len(config.deadline_tightness)
        * len(config.seeds)
        * config.repeats
    )
    return {
        exp: cells
        if exp == "e1"
        else cells
        * len(config.severities)
        * (sum(1 for _ in variants(config)) if exp == "e5" else 1)
        for exp in config.experiments
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument(
        "--plan-only", action="store_true", help="count the configured experimental cells"
    )
    parser.add_argument("--baseline-catalog", type=Path)
    args = parser.parse_args()
    try:
        source = args.config.read_bytes()
        config = parse_config(source)
        if args.baseline_catalog is not None:
            config = config.model_copy(
                update={
                    "baseline": config.baseline.model_copy(
                        update={"catalog_path": str(args.baseline_catalog.resolve())}
                    )
                }
            )
        if args.plan_only:
            print(json.dumps({"mode": config.mode, "cases": matrix_size(config)}, sort_keys=True))
            return 0
        command = shlex.join(["python", "-m", "experiments.run", "--config", str(args.config)])
        if args.baseline_catalog is not None:
            command += " --baseline-catalog " + shlex.quote(str(args.baseline_catalog.resolve()))
        run = run_experiment(config, source, ArtifactStore(_REPO / "artifacts"), command=command)
        print(f"{run.manifest.status}: {run.dir}")
        return 0 if run.manifest.status == "completed" else 2
    except KeyboardInterrupt:
        return 130
    except (ArtifactError, OSError, ValueError, RuntimeError) as error:
        print(f"Experiment failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
