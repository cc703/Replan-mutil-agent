"""Tests for the calibration coverage report."""

from typing import Any

from experiments.calibration.method_report import coverage


def test_coverage_separates_missing_inputs_and_paid_deferral() -> None:
    index = {
        "cells": [
            {
                "initial_status": "certified",
                "initial": {},
                "events": {
                    "light": {"status": "ACCEPTED", "input": {}},
                    "medium": {"status": "CLASS_HIT_NO_WITNESS", "input": None},
                    "heavy": {"status": "missing", "input": None},
                },
            }
        ]
    }
    result = coverage(index, [], [])
    assert result["events_registered"] == 3
    assert result["eligible_events"] == 1
    assert result["event_status"]["CLASS_HIT_NO_WITNESS"] == 1
    assert result["paid_methods"]["B1a"] == "deferred_paid"


def test_pairing_counts_failed_and_missing_by_condition() -> None:
    from experiments.calibration.method_report import pairing_coverage
    from experiments.contracts import ResultRow

    def row(case_id: str, method: str, valid: bool, load: float) -> ResultRow:
        return ResultRow(
            case_id=case_id,
            experiment="e1",
            scale="s",
            seed=0,
            repeat=0,
            factor="method",
            factor_value="default",
            severity="none",
            slot_minutes=5,
            method=method,
            source="offline",
            status="ok",
            input_sha256="same",
            event_sha256="same",
            generated=True,
            valid=valid,
            elapsed_s=1,
            extra_json=f'{{"case_metadata":{{"utilization":{load}}}}}',
        )

    def cell(case_id: str, load: int) -> dict[str, Any]:
        return {"case_id": case_id, "load": load, "tightness": 25, "initial": {}, "events": {}}

    index = {"cells": [cell("s-0-u80", 80), cell("s-1-u80", 80), cell("s-0-u95", 95)]}
    rows = [
        row("s-0-u80", "cp_sat", True, 0.8),
        row("s-0-u80", "edd", True, 0.8),
        row("s-1-u80", "cp_sat", False, 0.8),
        row("s-1-u80", "edd", True, 0.8),
        row("s-0-u95", "cp_sat", True, 0.95),
    ]
    reports = pairing_coverage(index, rows)
    selected = [x for x in reports if x["metric"] == "elapsed_s"]
    assert selected[0]["eligible"] == 2
    assert selected[0]["pairs"] == 1
    assert sum(selected[0]["excluded"].values()) == 1
    assert selected[1]["pairs"] == 0
    assert selected[1]["excluded"] == {"missing_or_pending": 1}
