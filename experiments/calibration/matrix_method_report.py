"""Summarize audited attempts, complete pairs, variance and measured method costs."""

import argparse
from collections import Counter, defaultdict
from itertools import combinations
import json
import math
from pathlib import Path
from statistics import mean, variance
from typing import Any

from experiments.calibration.matrix_method_audit import audit


def _distribution(values: list[float]) -> dict[str, Any]:
    ordered = sorted(values)
    return {
        "n": len(values),
        "mean": mean(values) if values else None,
        "p95_nearest_rank": ordered[math.ceil(0.95 * len(ordered)) - 1] if values else None,
        "max": max(values) if values else None,
        "p95_descriptive_only": len(values) < 20,
    }


def summarize(data: dict[str, Any]) -> dict[str, Any]:
    """Do not impute missing attempts; report denominators and separate variance levels."""
    rows, pending = data["rows"], data["pending"]
    attempts: dict[str, Counter[str]] = defaultdict(Counter)
    costs: dict[tuple[Any, ...], dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    grouped: dict[tuple[str, int], dict[str, dict[str, Any] | None]] = defaultdict(dict)
    quality: dict[tuple[Any, ...], dict[str, dict[str, list[float]]]] = defaultdict(
        lambda: defaultdict(lambda: defaultdict(list))
    )
    for entry in rows:
        row = entry["row"]
        bucket = attempts[f"{row['experiment']}:{entry['method']}"]
        bucket["attempted"] += 1
        bucket[f"status:{row['status']}"] += 1
        accepted = row["status"] == "ok" and row["valid"] is True
        bucket["valid"] += accepted
        bucket["invalid_or_no_plan"] += not accepted
        grouped[(entry["case_id"], entry["repeat"])][entry["method"]] = entry
        key = (
            entry["scale"],
            entry["load"],
            entry["tightness"],
            row["experiment"],
            entry["method"],
        )
        if accepted:
            for metric in ("tardiness", "moved", "switched", "mean_shift"):
                if row[metric] is not None:
                    quality[key][metric][entry["case_id"]].append(row[metric])
        for metric in (
            "wall_seconds",
            "cpu_seconds",
            "sampled_peak_working_set_bytes",
            "solver_calls",
        ):
            value = entry["cost"][metric]
            if value is not None:
                costs[key][metric].append(value)
    for entry in pending:
        experiment = "e2" if entry["case_id"] != entry["source_case_id"] else "e1"
        attempts[f"{experiment}:{entry['method']}"]["pending"] += 1
        grouped[(entry["case_id"], entry["repeat"])].setdefault(entry["method"], None)
    pairs: dict[str, dict[str, Any]] = {}
    for (_, _), methods in grouped.items():
        names = (
            ("cp_sat", "edd") if any(x in methods for x in ("cp_sat", "edd")) else ("b2", "b3", "m")
        )
        for left, right in combinations(names, 2):
            name = f"{left}:{right}"
            summary = pairs.setdefault(
                name,
                {
                    "registered": 0,
                    "complete_valid": 0,
                    "excluded": 0,
                    "differences": defaultdict(list),
                },
            )
            summary["registered"] += 1
            a, b = methods.get(left), methods.get(right)
            if (
                a is None
                or b is None
                or any(x["row"]["status"] != "ok" or x["row"]["valid"] is not True for x in (a, b))
            ):
                summary["excluded"] += 1
                continue
            summary["complete_valid"] += 1
            for metric in ("tardiness", "moved", "switched", "mean_shift"):
                x, y = a["row"][metric], b["row"][metric]
                if x is not None and y is not None:
                    summary["differences"][metric].append(
                        {"case_id": a["case_id"], "repeat": a["repeat"], "difference": x - y}
                    )
    for summary in pairs.values():
        variance_report = {}
        for metric, values in summary.pop("differences").items():
            per_case: dict[str, list[float]] = defaultdict(list)
            for value in values:
                per_case[value["case_id"]].append(value["difference"])
            means = [mean(x) for x in per_case.values()]
            within = [variance(x) for x in per_case.values() if len(x) >= 2]
            variance_report[metric] = {
                "paired_repeats": len(values),
                "inputs": len(means),
                "mean_difference": mean(means) if means else None,
                "between_input_variance_of_means": variance(means) if len(means) >= 2 else None,
                "inputs_with_repeat_variance": len(within),
                "mean_within_input_sample_variance": mean(within) if within else None,
            }
        summary["quality"] = variance_report
    strata = [
        {
            "scale": k[0],
            "load": k[1],
            "tightness": k[2],
            "experiment": k[3],
            "method": k[4],
            "metrics": {name: _distribution(v) for name, v in values.items()},
        }
        for k, values in sorted(costs.items())
    ]
    quality_strata = []
    for key, metrics in sorted(quality.items()):
        summaries = {}
        for metric, by_case in metrics.items():
            means = [mean(values) for values in by_case.values()]
            within = [variance(values) for values in by_case.values() if len(values) >= 2]
            summaries[metric] = {
                "inputs": len(means),
                "valid_repeats": sum(map(len, by_case.values())),
                "mean_of_input_means": mean(means),
                "between_input_variance_of_means": variance(means) if len(means) >= 2 else None,
                "inputs_with_repeat_variance": len(within),
                "mean_within_input_sample_variance": mean(within) if within else None,
            }
        quality_strata.append(
            {
                "scale": key[0],
                "load": key[1],
                "tightness": key[2],
                "experiment": key[3],
                "method": key[4],
                "metrics": summaries,
            }
        )
    initial = Counter(c["initial_status"] for c in data["cells"])
    events = Counter(e["status"] for c in data["cells"] for e in c["events"].values())
    inputs = sum(c["initial"] is not None for c in data["cells"])
    event_inputs = sum(e["input"] is not None for c in data["cells"] for e in c["events"].values())
    total = 6 * inputs + 9 * event_inputs
    return {
        "coverage": {
            "registered_cells": len(data["cells"]),
            "initial_status": dict(initial),
            "registered_events": sum(events.values()),
            "event_status": dict(events),
            "e1_inputs": inputs,
            "e2_inputs": event_inputs,
            "planned_attempts": total,
            "attempted": len(rows),
            "pending_in_supplied_shards": len(pending),
            "not_in_supplied_shards": total - len(rows) - len(pending),
        },
        "attempts": {k: dict(v) for k, v in attempts.items()},
        "pairs": pairs,
        "quality_strata": quality_strata,
        "cost_strata": strata,
        "notes": [
            "Pending counts cover supplied shards only; unselected shards are not attempts.",
            "Costs cover method execution only; sampled process working set is a lower bound and includes baseline memory.",
            "P95 is descriptive for fewer than 20 observations.",
            "Pair variance uses valid complete pairs; method strata use each valid attempt. Between-input variance is of input means and is not adjusted for repeat noise.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("artifacts"))
    parser.add_argument("--inputs-run", type=Path, required=True)
    parser.add_argument("--methods-run", type=Path, action="append", default=[])
    args = parser.parse_args()
    print(
        json.dumps(
            summarize(audit(args.root, args.inputs_run, args.methods_run)),
            ensure_ascii=False,
            allow_nan=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
