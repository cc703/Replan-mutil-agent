"""Repeated-input summary tests."""

import json
import pytest
from experiments.contracts import ResultRow
from experiments.repeat_reporting import summarize


def row(seed: int, repeat: int, value: float, digest: str = "frozen") -> ResultRow:
    return ResultRow(
        case_id=str(seed),
        experiment="e1",
        scale="s",
        seed=seed,
        repeat=repeat,
        factor="method",
        factor_value="default",
        severity="none",
        slot_minutes=5,
        method="cp_sat",
        source="offline",
        status="ok",
        input_sha256="input",
        event_sha256="event",
        elapsed_s=value,
        generated=True,
        valid=True,
        moved=value,
        extra_json=json.dumps({"case_metadata": {"frozen_input_sha256": digest}}),
    )


def test_two_levels_of_variance() -> None:
    rows = [row(seed, i, float(start + i)) for seed, start in [(1, 1), (2, 4)] for i in range(3)]
    within, between = summarize(rows, 3)
    assert [x["sample_variance"] for x in within if x["metric"] == "moved"] == [1, 1]
    result = next(x for x in between if x["metric"] == "moved")
    assert result["sample_variance"] == 4.5


def test_duplicate_and_drift_rejected() -> None:
    with pytest.raises(ValueError):
        summarize([row(1, 0, 1), row(1, 0, 2)], 3)
    with pytest.raises(ValueError):
        summarize([row(1, 0, 1), row(1, 1, 2, "other")], 3)


def test_missing_invalid_and_failed_time() -> None:
    rows = [
        row(1, 0, 1),
        row(1, 1, 2).model_copy(update={"valid": False, "status": "invalid"}),
        row(1, 2, 3).model_copy(update={"valid": None, "status": "timeout"}),
    ]
    within, _ = summarize(rows, 3)
    quality = next(x for x in within if x["metric"] == "moved")
    elapsed = next(x for x in within if x["metric"] == "elapsed_s")
    assert quality["valid"] == 1 and quality["sample_variance"] is None
    assert elapsed["valid"] == 3 and elapsed["sample_variance"] == 1
    within, _ = summarize(rows[:2], 3)
    assert next(x for x in within if x["metric"] == "moved")["missing_repeat_ids"] == [2]


def test_variance_boundaries_and_time_units() -> None:
    rows = [row(1, i, 2.0) for i in range(3)]
    within, _ = summarize(rows, 3)
    assert next(x for x in within if x["metric"] == "moved")["sample_variance"] == 0
    rows = [
        row(1, i, float(i + 1)).model_copy(update={"mean_shift": float(i + 1)}) for i in range(3)
    ]
    within, _ = summarize(rows[:2], 3)
    v = next(x for x in within if x["metric"] == "mean_shift")
    assert v["valid"] == 2 and v["mean"] == 7.5 and v["sample_variance"] == 12.5
    failed = [r.model_copy(update={"valid": False, "status": "invalid"}) for r in rows]
    within, _ = summarize(failed, 3)
    v = next(x for x in within if x["metric"] == "moved")
    assert v["valid"] == 0 and v["sample_variance"] is None


def test_out_of_range_repeat_is_rejected() -> None:
    with pytest.raises(ValueError):
        summarize([row(1, 3, 1)], 3)


def test_different_load_same_seed_remains_separate() -> None:
    a = row(1, 0, 1).model_copy(
        update={
            "extra_json": json.dumps(
                {
                    "case_metadata": {
                        "utilization": 0.6,
                        "deadline_tightness": 0.0,
                        "frozen_input_sha256": "a",
                    }
                }
            )
        }
    )
    b = row(1, 0, 2).model_copy(
        update={
            "extra_json": json.dumps(
                {
                    "case_metadata": {
                        "utilization": 0.8,
                        "deadline_tightness": 0.0,
                        "frozen_input_sha256": "b",
                    }
                }
            )
        }
    )
    within, between = summarize([a, b], 3)
    assert len([x for x in within if x["metric"] == "moved"]) == 2
    assert len([x for x in between if x["metric"] == "moved"]) == 2
