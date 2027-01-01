from experiments.calibration.matrix_method_report import summarize


def test_complete_pairs_failures_and_variances() -> None:
    rows = []
    for case_id, values in (("a", (1, 3, 5)), ("b", (2, 4, 6))):
        for repeat, value in enumerate(values):
            for method in ("cp_sat", "edd"):
                rows.append(
                    {
                        "case_id": case_id,
                        "source_case_id": case_id,
                        "repeat": repeat,
                        "method": method,
                        "scale": "s",
                        "load": 0.6,
                        "tightness": 0.25,
                        "row": {
                            "experiment": "e1",
                            "status": "ok",
                            "valid": not (case_id == "b" and repeat == 2 and method == "edd"),
                            "tardiness": value if method == "cp_sat" else 0,
                            "moved": None,
                            "switched": None,
                            "mean_shift": None,
                        },
                        "cost": {
                            "wall_seconds": 1,
                            "cpu_seconds": 2,
                            "sampled_peak_working_set_bytes": None,
                            "solver_calls": 1,
                        },
                    }
                )
    data = {
        "cells": [
            {
                "initial_status": "certified",
                "initial": {},
                "events": {"light": {"status": "PENDING", "input": None}},
            }
            for _ in range(2)
        ],
        "rows": rows,
        "pending": [],
    }
    result = summarize(data)
    pair = result["pairs"]["cp_sat:edd"]
    assert (pair["registered"], pair["complete_valid"], pair["excluded"]) == (6, 5, 1)
    quality = pair["quality"]["tardiness"]
    assert quality["inputs"] == 2 and quality["mean_within_input_sample_variance"] == 3
    assert quality["between_input_variance_of_means"] == 0
    assert result["attempts"]["e1:edd"]["invalid_or_no_plan"] == 1
    assert result["cost_strata"][0]["metrics"]["wall_seconds"]["n"] == 6
