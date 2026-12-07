"""Render Chinese experiment figures using a locally installed CJK font."""

from collections import defaultdict
from functools import cache
import json
from pathlib import Path

from matplotlib.axes import Axes
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.font_manager import FontProperties, findfont

from experiments.contracts import ResultRow

_FONTS = ["Microsoft YaHei", "Noto Sans CJK SC", "SimHei", "PingFang SC", "WenQuanYi Zen Hei"]
_EXPERIMENTS = {
    "e1": "E1 初始调度",
    "e2": "E2 单事件重规划",
    "e3": "E3 滚动仿真",
    "e4": "E4 消融实验",
    "e5": "E5 参数灵敏度",
}
_FACTORS = {
    "beta_alpha": "稳定性权重倍数（β/α）",
    "window_slots": "邻域窗口（时间槽）",
    "total_budget_s": "求解时限（秒）",
    "slot_minutes": "时间槽长度（分钟）",
}
_METHODS = {
    "cp_sat": "CP-SAT",
    "edd": "EDD",
    "b1a": "B1a",
    "b1b": "B1b",
    "b1c": "B1c",
    "b2": "B2 全量重排",
    "b3": "B3 规则修复",
    "m": "方案 M",
    "no_stability": "去稳定性项",
    "no_expansion": "去邻域扩张",
    "no_impact": "去影响域",
    "lexicographic": "字典序",
}
_SCALES = {"s": "小规模", "m": "中规模", "l": "大规模"}
_SEVERITIES = {"light": "轻度扰动", "medium": "中度扰动", "heavy": "重度扰动"}
_Y_LABELS = {"e1": "完工时间（分钟）", "e3": "累计改动任务数"}


@cache
def _chinese_font() -> FontProperties:
    try:
        filename = findfont(FontProperties(family=_FONTS), fallback_to_default=False)
    except ValueError as error:
        raise ValueError("未检测到中文字体，请安装 Noto Sans CJK SC 等简体中文字体") from error
    return FontProperties(fname=filename)


def _value(row: ResultRow, second: bool) -> float | None:
    if not second:
        return row.tardiness * row.slot_minutes if row.tardiness is not None else None
    if row.experiment == "e1":
        value = json.loads(row.extra_json).get("makespan_slots")
        return float(value) * row.slot_minutes if value is not None else None
    return row.moved


def _caption(row: ResultRow, valid: int, missing: int) -> tuple[str, str]:
    title = _EXPERIMENTS[row.experiment]
    conditions = [_SCALES[row.scale]]
    if row.severity in _SEVERITIES:
        conditions.append(_SEVERITIES[row.severity])
    metadata = json.loads(row.extra_json).get("case_metadata", {})
    utilization = metadata.get("utilization")
    tightness = metadata.get("deadline_tightness")
    if isinstance(utilization, (int, float)):
        conditions.append(f"目标利用率 {utilization:.0%}")
    if isinstance(tightness, (int, float)):
        conditions.append(f"截止期紧度 {tightness:g}")
    if row.factor != "slot_minutes":
        conditions.append(f"{row.slot_minutes} 分钟时间槽")
    conditions.append(f"有效 {valid} 个，有效数据缺失 {missing} 个")
    return title, " · ".join(conditions)


def _series(
    rows: list[ResultRow], method: str, levels: list[str], is_e5: bool, second: bool
) -> list[tuple[int, float, int]]:
    grouped: dict[str, list[float]] = defaultdict(list)
    for row in rows:
        if row.method == method and (value := _value(row, second)) is not None:
            grouped[row.factor_value if is_e5 else method].append(value)
    return [
        (index, sum(values) / len(values), len(values))
        for index, level in enumerate(levels)
        if (values := grouped.get(level))
    ]


def _panel(
    axis: Axes,
    rows: list[ResultRow],
    example: ResultRow,
    methods: list[str],
    levels: list[str],
    *,
    second: bool,
) -> None:
    font = _chinese_font()
    is_e5 = example.experiment == "e5"
    drawn = 0
    for method in methods:
        points = _series(rows, method, levels, is_e5, second)
        if not points:
            continue
        x_values, y_values, _ = zip(*points)
        axis.plot(
            x_values,
            y_values,
            marker="o",
            label=_METHODS[method],
            linestyle="-" if is_e5 else "None",
            clip_on=False,
        )
        drawn += 1
        for x, y, n in points:
            axis.annotate(
                f"{y:.2f}（{n} 次运行）",
                (x, y),
                xytext=(0, 7),
                textcoords="offset points",
                ha="center",
                fontsize=8,
                fontproperties=font,
            )
    if is_e5:
        ticks = [f"{float(level):g}" for level in levels]
        xlabel = _FACTORS[example.factor]
    else:
        ticks = [_METHODS[level] for level in levels]
        xlabel = "调度方法" if example.experiment == "e1" else "重规划方法"
    axis.set_xticks(range(len(levels)), ticks, fontproperties=font, fontsize=9)
    axis.set_xlim(-0.4, max(0.4, len(levels) - 0.6))
    axis.set_ylim(bottom=0)
    axis.set_ylim(top=axis.get_ylim()[1] * 1.19)
    axis.set_ylabel(
        _Y_LABELS.get(example.experiment, "改动任务数") if second else "加权延期（分钟）",
        fontproperties=font,
    )
    axis.set_xlabel(xlabel, fontproperties=font)
    if is_e5 and drawn:
        axis.legend(prop=font, loc="upper right")
    if not drawn:
        axis.text(
            0.5, 0.5, "无有效数据", transform=axis.transAxes, ha="center", fontproperties=font
        )


def plot_group(rows: list[ResultRow], png: Path, svg: Path) -> bool:
    """Keep comparable methods or parameter levels together on shared axes."""
    eligible = [row for row in rows if row.valid is True and row.source != "stub"]
    if not any(_value(row, second) is not None for row in eligible for second in (False, True)):
        return False
    example = rows[0]
    methods = [name for name in _METHODS if any(row.method == name for row in rows)]
    levels = (
        sorted({row.factor_value for row in rows}, key=float)
        if example.experiment == "e5"
        else methods
    )
    figure = Figure(figsize=(10.4, 5.1), layout="constrained")
    FigureCanvasAgg(figure)
    for index, axis in enumerate(figure.subplots(1, 2)):
        _panel(axis, eligible, example, methods, levels, second=bool(index))
    title, caption = _caption(example, len(eligible), len(rows) - len(eligible))
    figure.suptitle(f"{title}\n{caption}", fontproperties=_chinese_font(), fontsize=12)
    figure.savefig(png, dpi=150)
    figure.savefig(svg)
    return True
