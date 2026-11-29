from pathlib import Path

from matplotlib.figure import Figure
from matplotlib.font_manager import FontProperties
import pytest

from experiments import plots
from experiments.plots import _value
from experiments.contracts import ResultRow


def _row() -> ResultRow:
    return ResultRow(
        case_id="c",
        experiment="e1",
        scale="s",
        seed=1,
        repeat=0,
        factor="method",
        factor_value="default",
        severity="none",
        slot_minutes=5,
        method="m",
        source="offline",
        status="ok",
        input_sha256="x",
        event_sha256="y",
        generated=True,
        valid=True,
        tardiness=2.0,
        extra_json='{"makespan_slots": 4}',
    )


def test_plot_values_use_physical_time_and_recorded_moves() -> None:
    row = _row()
    assert _value(row, False) == 10.0
    assert _value(row, True) == 20.0
    rolling = row.model_copy(update={"experiment": "e3", "moved": 7.0})
    assert _value(rolling, True) == 7.0


def test_chinese_sensitivity_axis_keeps_both_slot_sizes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    rows = [
        _row().model_copy(
            update={
                "experiment": "e5",
                "factor": "slot_minutes",
                "factor_value": str(value),
                "slot_minutes": value,
                "moved": 2.0,
            }
        )
        for value in (5, 10)
    ]
    figures: list[Figure] = []

    def savefig(figure: Figure, _path: Path, **_options: object) -> None:
        figures.append(figure)

    monkeypatch.setattr(plots, "_chinese_font", FontProperties)
    monkeypatch.setattr(Figure, "savefig", savefig)
    assert plots.plot_group(rows, tmp_path / "chart.png", tmp_path / "chart.svg")
    assert len(figures) == 2 and figures[0] is figures[1]
    for axis in figures[0].axes:
        assert axis.get_xlabel() == "时间槽长度（分钟）"
        assert [label.get_text() for label in axis.get_xticklabels()] == ["5", "10"]
