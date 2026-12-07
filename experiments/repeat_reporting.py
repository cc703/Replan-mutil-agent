"""Audit repeated attempts and summarize within and between inputs."""

import json
from collections import defaultdict
from statistics import mean, variance
from typing import Any

from .contracts import ResultRow

_METRICS = ("tardiness", "moved", "switched", "mean_shift", "urgent_delay", "elapsed_s", "makespan")
_TIME = {"tardiness", "mean_shift", "urgent_delay", "makespan"}


def summarize(
    rows: list[ResultRow], expected: int
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    groups = defaultdict(list)
    for row in rows:
        meta = json.loads(row.extra_json).get("case_metadata", {})
        condition = (
            row.scale,
            row.factor,
            row.factor_value,
            row.severity,
            row.slot_minutes,
            str(meta.get("utilization")),
            str(meta.get("deadline_tightness")),
        )
        groups[(condition, row.case_id, row.seed, row.method)].append(row)
    identities = defaultdict(set)
    for (condition, case_id, seed, _method), subset in groups.items():
        for row in subset:
            digest = json.loads(row.extra_json).get("case_metadata", {}).get("frozen_input_sha256")
            if digest:
                identities[(condition, case_id, seed)].add(digest)
    if any(len(values) > 1 for values in identities.values()):
        raise ValueError("frozen input hash drift across methods")
    within: list[dict[str, Any]] = []
    between: dict[Any, list[dict[str, Any]]] = defaultdict(list)
    for (condition, case_id, seed, method), subset in groups.items():
        ids = [r.repeat for r in subset]
        if len(set(ids)) != len(ids) or any(i < 0 or i >= expected for i in ids):
            raise ValueError("duplicate or out-of-range repeat")
        hashes = [
            json.loads(r.extra_json).get("case_metadata", {}).get("frozen_input_sha256")
            for r in subset
        ]
        if any(hashes) and (not all(hashes) or len(set(hashes)) != 1):
            raise ValueError("frozen input hash drift")
        for metric in _METRICS:
            vals = []
            for row in subset:
                value = (
                    json.loads(row.extra_json).get("makespan_slots")
                    if metric == "makespan"
                    else getattr(row, metric)
                )
                eligible = row.status != "skipped" if metric == "elapsed_s" else row.valid is True
                if eligible and row.source != "stub" and value is not None:
                    vals.append(float(value) * (row.slot_minutes if metric in _TIME else 1))
            item = {
                "condition": list(condition),
                "case_id": case_id,
                "seed": seed,
                "method": method,
                "metric": metric,
                "expected_repeats": expected,
                "repeat_ids": sorted(ids),
                "attempted": sum(r.status != "skipped" for r in subset),
                "valid": len(vals),
                "missing_repeat_ids": sorted(set(range(expected)) - set(ids)),
                "statuses": [
                    {"repeat": r.repeat, "status": r.status, "reason": r.reason} for r in subset
                ],
                "identity_status": "verified" if all(hashes) else "legacy_unverified",
                "mean": mean(vals) if vals else None,
                "sample_variance": variance(vals) if len(vals) >= 2 else None,
                "variance_reason": None if len(vals) >= 2 else "fewer_than_two_values",
                "unit": "minutes"
                if metric in _TIME
                else "seconds"
                if metric == "elapsed_s"
                else "count",
            }
            within.append(item)
            if vals:
                between[(condition, method, metric)].append(item)
    across = []
    for (condition, method, metric), items in between.items():
        values = [i["mean"] for i in items]
        across.append(
            {
                "condition": list(condition),
                "method": method,
                "metric": metric,
                "input_count": len(values),
                "mean": mean(values),
                "sample_variance": variance(values) if len(values) >= 2 else None,
                "valid_repeats_by_input": [
                    {"case_id": i["case_id"], "seed": i["seed"], "n": i["valid"]} for i in items
                ],
            }
        )
    return within, across
