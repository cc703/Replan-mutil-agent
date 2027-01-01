"""Construct and archive a reproducible baseline catalog."""

import argparse
import hashlib
from itertools import product
from pathlib import Path
from time import perf_counter

from scheduler_core.io import ArtifactStore, Run
from scheduler_core.validate import validate
from .baseline_store import fingerprint, key
from .config import ExperimentConfig, load_config
from .feasible import construct_baseline
from .feasible_events import build_event_bundle


def audit(config: ExperimentConfig, source: bytes, store: ArtifactStore, command: str) -> Run:
    run = store.new_run(
        "experiment",
        config.name,
        "baseline-audit",
        command=command,
        config=source,
        seeds=config.seeds,
    )
    outputs = []
    index: dict[str, dict[str, str]] = {}
    started = perf_counter()
    try:
        for scale, util, tightness, seed in product(
            config.scales, config.utilizations, config.deadline_tightness, config.seeds
        ):
            fp = fingerprint(
                scale,
                util,
                tightness,
                seed,
                config.baseline,
                config.objective_weight_decimals,
                config.event_search_limit,
            )
            cell = key(fp)
            baseline = construct_baseline(
                scale,
                util,
                tightness,
                seed,
                settings=config.baseline,
                decimals=config.objective_weight_decimals,
                event_search_limit=config.event_search_limit,
            )
            bundles = {}
            report = None
            if baseline.instance is not None and baseline.base is not None:
                report = validate(baseline.instance, baseline.base)
                if not report.passed:
                    raise ValueError("constructed baseline failed validation")
                bundles = {
                    severity: build_event_bundle(
                        baseline.instance,
                        baseline.base,
                        severity,
                        search_limit=config.event_search_limit,
                    ).model_dump(mode="json")
                    for severity in ("light", "medium", "heavy")
                }
            rel = f"raw/cells/{cell}.json"
            run.write_json(
                rel,
                {
                    "fingerprint": fp,
                    "baseline": baseline.model_dump(mode="json"),
                    "validation": report.model_dump(mode="json") if report else None,
                    "bundles": bundles,
                },
            )
            data = (run.dir / rel).read_bytes()
            index[cell] = {"path": rel, "sha256": hashlib.sha256(data).hexdigest()}
            outputs.append(rel)
        run.write_json("catalog.json", index)
        digest = hashlib.sha256((run.dir / "catalog.json").read_bytes()).hexdigest()
        run.path("catalog.sha256").write_text(digest + "\n", encoding="ascii")
        run.write_json(
            "raw/timing.json",
            {"preparation_seconds": perf_counter() - started, "requested": len(index)},
        )
        outputs += ["catalog.json", "catalog.sha256", "raw/timing.json"]
        run.finish("completed", outputs=outputs)
    except BaseException:
        run.finish("failed", outputs=outputs)
        raise
    return run


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    config = load_config(args.config)
    if config.baseline.strategy != "constructive_v1":
        raise ValueError("audit requires constructive_v1")
    run = audit(
        config,
        args.config.read_bytes(),
        ArtifactStore(Path(__file__).resolve().parents[1] / "artifacts"),
        f"python -m experiments.baseline_audit --config {args.config}",
    )
    print(run.dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
