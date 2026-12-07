"""Coverage and report generation from persisted result rows."""

import csv
import json
from collections import defaultdict
from typing import Any, Sequence
from experiments.contracts import ResultRow
from experiments.config import ExperimentConfig
from experiments.plots import plot_group
from scheduler_core.io import Run


_METHOD_DETAILS = {
    "e1": [
        "CP-SAT 与 EDD 使用同一初始实例。完工时间为最后一项任务的结束时刻，按分钟显示。",
    ],
    "e2": [
        "每组方法共享同一实例、基准计划、扰动和求解时限。扰动强度按直接受影响的待执行任务比例划分。",
        "无法为请求强度构造单事件的案例保留缺失记录，并计入覆盖情况。",
    ],
    "e3": [
        "同一案例的各方法共享外生事件序列。工期采样使用相同任务标识、执行次数和随机种子，触发时刻可随执行状态变化。",
        "累计改动根据每次被采用的计划与其前一版本比较。覆盖报告同时保留未采用方案与未完成任务。",
    ],
    "e4": [
        "去邻域扩张采用 B2s 全释放，保留稳定性目标。其单次全域求解的预算分配和采样策略与 M 的逐层权重网格有差异。",
        "去影响域省略后继及设备邻近闭包。它与 M 使用同一层级、权重网格及剩余预算分配。",
        "字典序先比较延期，再比较改动，最后用紧急任务完成时间打破平局。有限时限内的可行解只代表已找到的方案。即使某个子问题证得最优，也不代表已证明全局字典序最优。",
    ],
    "e5": [
        "各参数轴只改变一个因素。时间槽对照从同一物理输入重建实例及基准计划，并保留物理来源哈希。",
        "工期、释放时刻、最小间隔和准备时间向上取整；截止期、最大间隔和时域上界向下取整；资源占用向外取整并截到有效时域。尾部不足一槽的时间不进入求解。",
        "图表和配对统计将时间指标换算成分钟。求解目标仍按各粒度的原生槽值和原有权重语义计算，粗粒度舍入可能改变可行性。",
    ],
}


def _methodology(experiment: str, config: ExperimentConfig) -> dict[str, object]:
    return {
        "notes": [
            f"所有对照方法共享同一份按 {config.objective_weight_decimals} 位小数处理的任务权重。",
            "现有校验器约束未经授权放宽的可协商截止期，可行计划的延期通常为零。",
            "统计使用配对案例。工程小样本只用于验证流程，正式推断需要完整研究样本。",
            *(_METHOD_DETAILS[experiment]),
        ],
        "online_enabled": config.online_enabled,
    }


def render(rows: Sequence[ResultRow], run: Run, config: ExperimentConfig) -> list[str]:
    """Read authoritative CSV and save per-experiment coverage and plots."""
    del rows
    with (run.dir / "raw/results.csv").open(encoding="utf-8", newline="") as f:
        records = list(csv.DictReader(f))
    parsed = []
    for record in records:
        parsed.append(
            ResultRow.model_validate_json(
                json.dumps(
                    {
                        k: (
                            None
                            if v == ""
                            else (
                                int(v)
                                if k
                                in {
                                    "schema_version",
                                    "seed",
                                    "repeat",
                                    "slot_minutes",
                                    "violations",
                                    "level",
                                }
                                else float(v)
                                if k
                                in {
                                    "elapsed_s",
                                    "tardiness",
                                    "moved",
                                    "switched",
                                    "mean_shift",
                                    "urgent_delay",
                                    "gap",
                                }
                                else v.lower() == "true"
                                if k in {"generated", "valid"}
                                else v
                            )
                        )
                        for k, v in record.items()
                    }
                )
            )
        )
    groups: dict[str, list[ResultRow]] = defaultdict(list)
    for row in parsed:
        groups[row.experiment].append(row)
    outputs = []
    for experiment in config.experiments:
        group = groups[experiment]
        from .repeat_reporting import summarize

        within, between = summarize(group, config.repeats)
        for name, data in (("repeat-summary", within), ("between-input-summary", between)):
            output = f"reports/{experiment}-{name}.json"
            run.write_json(output, data)
            outputs.append(output)
        coverage = {}
        for method in sorted({r.method for r in group}):
            subset = [r for r in group if r.method == method]
            eligible = [r for r in subset if r.source != "stub"]
            generated = sum(r.generated for r in eligible)
            valid = sum(r.valid is True for r in eligible)
            invalid = sum(r.valid is False for r in eligible)
            coverage[method] = {
                "requested": len(subset),
                "excluded_stub": len(subset) - len(eligible),
                "generated": generated,
                "valid": valid,
                "failed": len(eligible) - valid,
                "feasible_rate": valid / len(eligible) if eligible else None,
                "hard_violation_rate": invalid / generated
                if generated and all(r.valid is not None for r in eligible if r.generated)
                else None,
            }
        path = f"reports/{experiment}-coverage.json"
        run.write_json(
            path,
            {
                "coverage": coverage,
                "repeat_coverage": repeat_coverage(group, config.repeats),
                "rolling_evidence": [
                    {
                        "case_id": r.case_id,
                        "method": r.method,
                        "status": r.status,
                        "valid": r.valid,
                        "metrics": rolling_evidence(r),
                        "attempt_statuses": json.loads(r.extra_json).get("attempt_statuses"),
                    }
                    for r in group
                ]
                if experiment == "e3"
                else [],
                "comparisons": comparisons(
                    group, config.bootstrap_samples, config.statistics_seed, config.repeats
                ),
                "parameter_comparisons": parameter_comparisons(
                    group, config.bootstrap_samples, config.statistics_seed, config.repeats
                )
                if experiment == "e5"
                else [],
                "mode": config.mode,
                "methodology": _methodology(experiment, config),
            },
        )
        outputs.append(path)
        plot_conditions: dict[tuple[str, ...], list[ResultRow]] = defaultdict(list)
        for row in group:
            meta = json.loads(row.extra_json).get("case_metadata", {})
            key = (
                row.scale,
                row.factor,
                "all levels" if experiment == "e5" else row.factor_value,
                row.severity,
                "varies"
                if experiment == "e5" and row.factor == "slot_minutes"
                else str(row.slot_minutes),
                str(meta.get("utilization")),
                str(meta.get("deadline_tightness")),
            )
            plot_conditions[key].append(row)
        for index, condition in enumerate(sorted(plot_conditions), start=1):
            png, svg = f"plots/{experiment}-{index:03}.png", f"plots/{experiment}-{index:03}.svg"
            if plot_group(plot_conditions[condition], run.path(png), run.path(svg)):
                outputs.extend([png, svg])
    return outputs


def repeat_coverage(rows: Sequence[ResultRow], expected: int) -> dict[str, Any]:
    """Count distinct inputs and row-complete and valid-complete inputs per method."""
    groups: dict[tuple[Any, ...], list[ResultRow]] = defaultdict(list)
    for row in rows:
        meta = json.loads(row.extra_json).get("case_metadata", {})
        identity = (
            row.scale,
            row.factor,
            row.factor_value,
            row.severity,
            row.slot_minutes,
            meta.get("utilization"),
            meta.get("deadline_tightness"),
            row.case_id,
            row.seed,
        )
        groups[(*identity, row.method)].append(row)
    by_method: dict[str, dict[str, int]] = {}
    required = set(range(expected))
    for key, subset in groups.items():
        method = key[-1]
        counts = by_method.setdefault(
            method, {"row_complete_inputs": 0, "valid_complete_inputs": 0}
        )
        complete = len(subset) == expected and {r.repeat for r in subset} == required
        if complete:
            counts["row_complete_inputs"] += 1
            if all(r.valid is True and r.source != "stub" for r in subset):
                counts["valid_complete_inputs"] += 1
    return {
        "independent_inputs": len({key[:-1] for key in groups}),
        "attempt_rows": len(rows),
        "by_method": by_method,
    }


def comparisons(
    rows: list[ResultRow], samples: int, seed: int, expected: int | None = None
) -> list[dict[str, object]]:
    """Compare methods within conditions, averaging repeats before pairing."""
    from itertools import combinations
    from experiments.stats import bootstrap_ci, holm, wilcoxon

    conditions: dict[tuple[str, ...], list[ResultRow]] = defaultdict(list)
    for row in rows:
        meta = json.loads(row.extra_json).get("case_metadata", {})
        conditions[
            (
                row.scale,
                row.factor,
                row.factor_value,
                row.severity,
                str(row.slot_minutes),
                str(meta.get("utilization")),
                str(meta.get("deadline_tightness")),
            )
        ].append(row)
    result: list[dict[str, object]] = []
    for condition, subset in conditions.items():
        family: list[dict[str, Any]] = []
        for metric in ("tardiness", "moved", "switched", "mean_shift", "urgent_delay", "elapsed_s"):
            means: dict[str, dict[tuple[str, int, int, str, str], list[float]]] = defaultdict(
                lambda: defaultdict(list)
            )
            for row in subset:
                value = getattr(row, metric)
                if row.valid is True and row.source != "stub" and value is not None:
                    key = (
                        row.case_id,
                        row.seed,
                        row.repeat,
                        row.input_sha256,
                        row.event_sha256,
                    )
                    means[row.method][key].append(
                        float(value) * row.slot_minutes
                        if metric in {"tardiness", "mean_shift", "urgent_delay"}
                        else float(value)
                    )
            family = []
            for left, right in combinations(sorted({r.method for r in subset}), 2):
                keys = means[left].keys() & means[right].keys()
                per_case: dict[tuple[str, int], list[float]] = defaultdict(list)
                for k in sorted(keys):
                    per_case[(k[0], k[1])].append(
                        sum(means[left][k]) / len(means[left][k])
                        - sum(means[right][k]) / len(means[right][k])
                    )
                differences = [sum(v) / len(v) for v in per_case.values()]
                test = (
                    wilcoxon(differences)
                    if differences
                    else {"n": 0, "p": None, "rank_biserial": None, "method": "insufficient"}
                )
                family.append(
                    {
                        "condition": list(condition),
                        "metric": metric,
                        "methods": [left, right],
                        "pairs": len(differences),
                        "paired_repeats_by_input": _pair_coverage(
                            subset, left, right, metric, per_case, expected
                        ),
                        "test": test,
                        "ci_mean_difference": bootstrap_ci(differences, samples, seed),
                        "interpretation": "exploratory"
                        if len(differences) >= 2
                        else "insufficient",
                    }
                )
            eligible = [item for item in family if item["test"]["p"] is not None]
            for item in family:
                item["holm_p"] = None
            for item, p in zip(eligible, holm([float(item["test"]["p"]) for item in eligible])):
                item["holm_p"] = p
            result.extend(family)
    return result


def _pair_coverage(
    rows: list[ResultRow],
    left: str,
    right: str,
    metric: str,
    paired: dict[tuple[str, int], list[float]],
    expected: int | None,
) -> list[dict[str, Any]]:
    """Explain every unpaired attempt, including inputs with no usable pairs."""
    relevant = [r for r in rows if r.method in {left, right}]
    inputs = sorted({(r.case_id, r.seed) for r in relevant})
    result = []
    for key in inputs:
        part = [r for r in relevant if (r.case_id, r.seed) == key]
        ids = range(expected) if expected is not None else sorted({r.repeat for r in part})
        exclusions = []
        for repeat in ids:
            a = next((r for r in part if r.method == left and r.repeat == repeat), None)
            b = next((r for r in part if r.method == right and r.repeat == repeat), None)
            reason = None
            if a is None or b is None:
                reason = "missing_row"
            elif any(
                r.valid is not True or r.source == "stub" or getattr(r, metric) is None
                for r in (a, b)
            ):
                reason = f"ineligible: {a.status}/{a.reason}; {b.status}/{b.reason}"
            elif a.input_sha256 != b.input_sha256 or a.event_sha256 != b.event_sha256:
                reason = "hash_mismatch"
            if reason:
                exclusions.append({"repeat": repeat, "reason": reason})
        result.append(
            {
                "case_id": key[0],
                "seed": key[1],
                "paired_repeats": len(paired.get(key, [])),
                "exclusions": exclusions,
            }
        )
    return result


def rolling_evidence(row: ResultRow) -> dict[str, Any] | None:
    """Preserve simulation totals and calculate utilization from resource slots."""
    metrics = json.loads(row.extra_json).get("rolling_metrics")
    if not isinstance(metrics, dict):
        return None
    busy = metrics.get("busy_slots", {})
    available = metrics.get("available_slots", {})
    denominator = sum(available.values())
    return {**metrics, "utilization": sum(busy.values()) / denominator if denominator else None}


def parameter_comparisons(
    rows: list[ResultRow], samples: int, seed: int, expected: int | None = None
) -> list[dict[str, Any]]:
    """Compare E5 levels on the same physical cases, collapsing paired repeats."""
    from itertools import combinations
    from experiments.stats import bootstrap_ci, holm, wilcoxon

    groups: dict[tuple[str, ...], list[ResultRow]] = defaultdict(list)
    for row in rows:
        meta = json.loads(row.extra_json).get("case_metadata", {})
        group_key = (
            row.method,
            row.scale,
            row.factor,
            row.severity,
            str(meta.get("utilization")),
            str(meta.get("deadline_tightness")),
        )
        groups[group_key].append(row)
    output: list[dict[str, Any]] = []
    for condition, subset in groups.items():
        for metric in ("tardiness", "moved", "switched", "mean_shift", "urgent_delay", "elapsed_s"):
            values: dict[str, dict[tuple[str, int, int, str], float]] = defaultdict(dict)
            for row in subset:
                meta = json.loads(row.extra_json).get("case_metadata", {})
                physical = meta.get("physical_sha256")
                value = getattr(row, metric)
                if (
                    row.valid is True
                    and row.source != "stub"
                    and value is not None
                    and isinstance(physical, str)
                ):
                    key = (row.case_id, row.seed, row.repeat, physical)
                    values[row.factor_value][key] = (
                        float(value) * row.slot_minutes
                        if metric in {"tardiness", "mean_shift", "urgent_delay"}
                        else float(value)
                    )
            family: list[dict[str, Any]] = []
            for left, right in combinations(sorted({r.factor_value for r in subset}), 2):
                per_case: dict[tuple[str, int, str], list[float]] = defaultdict(list)
                for key in sorted(values[left].keys() & values[right].keys()):
                    per_case[(key[0], key[1], key[3])].append(
                        values[left][key] - values[right][key]
                    )
                differences = [sum(v) / len(v) for v in per_case.values()]
                family.append(
                    {
                        "condition": list(condition),
                        "metric": metric,
                        "levels": [left, right],
                        "pairs": len(differences),
                        "paired_repeats_by_input": _parameter_coverage(
                            subset, left, right, metric, per_case, expected
                        ),
                        "test": wilcoxon(differences)
                        if differences
                        else {"n": 0, "p": None, "rank_biserial": None, "method": "insufficient"},
                        "ci_mean_difference": bootstrap_ci(differences, samples, seed),
                        "interpretation": "exploratory"
                        if len(differences) >= 2
                        else "insufficient",
                        "time_unit": "minutes"
                        if metric in {"tardiness", "mean_shift", "urgent_delay"}
                        else "seconds"
                        if metric == "elapsed_s"
                        else None,
                    }
                )
            eligible = [item for item in family if item["test"]["p"] is not None]
            for item in family:
                item["holm_p"] = None
            for item, p in zip(eligible, holm([float(item["test"]["p"]) for item in eligible])):
                item["holm_p"] = p
            output.extend(family)
    return output


def _parameter_coverage(
    rows: list[ResultRow],
    left: str,
    right: str,
    metric: str,
    paired: dict[tuple[str, int, str], list[float]],
    expected: int | None,
) -> list[dict[str, Any]]:
    """Record each level pairing and the reason a repeat was excluded."""
    relevant = [r for r in rows if r.factor_value in {left, right}]
    inputs = sorted({(r.case_id, r.seed) for r in relevant})
    result = []
    for case_id, seed in inputs:
        part = [r for r in relevant if r.case_id == case_id and r.seed == seed]
        ids = range(expected) if expected is not None else sorted({r.repeat for r in part})
        exclusions = []
        for repeat in ids:
            a = next((r for r in part if r.factor_value == left and r.repeat == repeat), None)
            b = next((r for r in part if r.factor_value == right and r.repeat == repeat), None)
            reason = None
            if a is None or b is None:
                reason = "missing_row"
            elif any(
                r.valid is not True or r.source == "stub" or getattr(r, metric) is None
                for r in (a, b)
            ):
                reason = f"ineligible: {a.status}/{a.reason}; {b.status}/{b.reason}"
            else:
                ah = json.loads(a.extra_json).get("case_metadata", {}).get("physical_sha256")
                bh = json.loads(b.extra_json).get("case_metadata", {}).get("physical_sha256")
                if not isinstance(ah, str) or ah != bh:
                    reason = "physical_hash_mismatch_or_missing"
            if reason:
                exclusions.append({"repeat": repeat, "reason": reason})
        count = sum(len(v) for k, v in paired.items() if k[:2] == (case_id, seed))
        result.append(
            {"case_id": case_id, "seed": seed, "paired_repeats": count, "exclusions": exclusions}
        )
    return result
