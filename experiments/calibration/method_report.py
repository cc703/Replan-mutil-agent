"""Coverage and pairing exclusions for calibration method runs."""

from collections import Counter, defaultdict
from itertools import combinations
from typing import Any

from experiments.config import ExperimentConfig
from experiments.contracts import ResultRow
from experiments.reporting import render as render_existing
from scheduler_core.io.artifacts import Run


def coverage(
    index: dict[str, Any], rows: list[ResultRow], pending: list[dict[str, Any]]
) -> dict[str, Any]:
    """Describe input eligibility and attempted and valid methods separately."""
    cells = index["cells"]
    events = [event for cell in cells for event in cell["events"].values()]
    return {
        "initial_registered": len(cells),
        "initial_status": dict(Counter(cell["initial_status"] for cell in cells)),
        "initial_with_instance": sum(cell["initial"] is not None for cell in cells),
        "events_registered": len(events),
        "event_status": dict(Counter(event["status"] for event in events)),
        "eligible_events": sum(event["input"] is not None for event in events),
        "attempted": dict(Counter(row.method for row in rows)),
        "valid": dict(Counter(row.method for row in rows if row.valid is True)),
        "pending": pending,
        "paid_methods": {name: "deferred_paid" for name in ("B1a", "B1b", "B1c")},
    }


def pairing_coverage(index: dict[str, Any], rows: list[ResultRow]) -> list[dict[str, Any]]:
    """Account for every eligible input within each condition and metric."""
    groups: dict[tuple[str, str, float, float, str], set[str]] = defaultdict(set)
    for cell in index["cells"]:
        scale = cell["case_id"].split("-")[0]
        factors = (scale, cell["load"] / 100, cell["tightness"] / 100)
        if cell["initial"] is not None:
            groups[("e1", *factors, "none")].add(cell["case_id"])
        for severity, event in cell["events"].items():
            if event["input"] is not None:
                groups[("e2", *factors, severity)].add(f"{cell['case_id']}-{severity}")
    lookup = {(row.case_id, row.method): row for row in rows}
    result = []
    for condition, cases in sorted(groups.items()):
        methods = ("cp_sat", "edd") if condition[0] == "e1" else ("b2", "b3", "m")
        for left, right in combinations(methods, 2):
            for metric in (
                "tardiness",
                "moved",
                "switched",
                "mean_shift",
                "urgent_delay",
                "elapsed_s",
            ):
                excluded: Counter[str] = Counter()
                pairs = 0
                attempted = {method: 0 for method in (left, right)}
                valid = {method: 0 for method in (left, right)}
                for case_id in sorted(cases):
                    a, b = lookup.get((case_id, left)), lookup.get((case_id, right))
                    for method, row in ((left, a), (right, b)):
                        if row is not None:
                            attempted[method] += 1
                            valid[method] += row.valid is True
                    if a is None or b is None:
                        excluded["missing_or_pending"] += 1
                    elif a.valid is not True or b.valid is not True:
                        excluded[f"invalid_or_no_plan:{a.status}/{b.status}"] += 1
                    elif a.input_sha256 != b.input_sha256 or a.event_sha256 != b.event_sha256:
                        excluded["hash_mismatch"] += 1
                    elif getattr(a, metric) is None or getattr(b, metric) is None:
                        excluded["metric_missing"] += 1
                    else:
                        pairs += 1
                result.append(
                    {
                        "condition": list(condition),
                        "methods": [left, right],
                        "metric": metric,
                        "eligible": len(cases),
                        "attempted": attempted,
                        "valid": valid,
                        "pairs": pairs,
                        "excluded": dict(excluded),
                    }
                )
    return result


def render(
    rows: list[ResultRow],
    run: Run,
    config: ExperimentConfig,
    index: dict[str, Any],
    pending: list[dict[str, Any]],
) -> list[str]:
    """Render existing CSV reports and add input coverage and pairing details."""
    result = render_existing(rows, run, config)
    name = "reports/calibration-coverage.json"
    run.write_json(name, coverage(index, rows, pending))
    result.append(name)
    name = "reports/calibration-pairing.json"
    run.write_json(name, pairing_coverage(index, rows))
    result.append(name)
    return result
