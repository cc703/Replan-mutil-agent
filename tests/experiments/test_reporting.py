from experiments.contracts import ResultRow
from experiments.reporting import comparisons


def test_pairing_averages_repeats_and_rejects_hash_mismatch() -> None:
    def row(method: str, repeat: int, value: float, event: str = "same") -> ResultRow:
        return ResultRow(
            case_id="physical",
            experiment="e1",
            scale="s",
            seed=1,
            repeat=repeat,
            factor="method",
            factor_value="default",
            severity="none",
            slot_minutes=5,
            method=method,
            source="offline",
            status="ok",
            input_sha256="same",
            event_sha256=event,
            generated=True,
            valid=True,
            tardiness=value,
        )

    rows = [
        row("a", 0, 2.0),
        row("b", 0, 1.0),
        row("a", 1, 4.0),
        row("b", 1, 1.0),
        row("b", 2, 20.0, "different"),
    ]
    entry = next(c for c in comparisons(rows, 100, 3) if c["metric"] == "tardiness")
    assert entry["pairs"] == 1
    assert entry["interpretation"] == "insufficient"


def test_parameter_pairing_uses_physical_identity_and_minutes() -> None:
    from experiments.reporting import parameter_comparisons
    import json

    base = dict(
        case_id="physical",
        experiment="e5",
        scale="s",
        seed=1,
        repeat=0,
        factor="slot_minutes",
        severity="light",
        method="m",
        source="offline",
        status="ok",
        input_sha256="input",
        event_sha256="event",
        generated=True,
        valid=True,
        extra_json=json.dumps({"case_metadata": {"physical_sha256": "common"}}),
    )
    rows = [
        ResultRow.model_validate(
            {**base, "factor_value": "5", "slot_minutes": 5, "tardiness": 2.0}
        ),
        ResultRow.model_validate(
            {**base, "factor_value": "10", "slot_minutes": 10, "tardiness": 1.0}
        ),
    ]
    test = next(c for c in parameter_comparisons(rows, 100, 1) if c["metric"] == "tardiness")
    assert test["pairs"] == 1 and test["test"]["method"] == "all_zero"


def test_pair_coverage_includes_zero_and_reason() -> None:
    from experiments.reporting import _pair_coverage
    from experiments.contracts import ResultRow

    base = dict(
        case_id="c",
        experiment="e1",
        scale="s",
        seed=1,
        repeat=0,
        factor="method",
        factor_value="default",
        severity="none",
        slot_minutes=5,
        source="offline",
        status="no_plan",
        input_sha256="x",
        event_sha256="y",
        generated=False,
    )
    rows = [
        ResultRow.model_validate({**base, "method": "a"}),
        ResultRow.model_validate({**base, "method": "b"}),
    ]
    result = _pair_coverage(rows, "a", "b", "elapsed_s", {}, 3)[0]
    assert result["paired_repeats"] == 0
    assert len(result["exclusions"]) == 3
    assert result["exclusions"][1]["reason"] == "missing_row"


def test_parameter_zero_pairs_explain_missing_and_failure() -> None:
    import json
    from experiments.reporting import parameter_comparisons

    base = dict(
        case_id="c",
        experiment="e5",
        scale="s",
        seed=1,
        repeat=0,
        factor="slot_minutes",
        severity="light",
        slot_minutes=5,
        method="m",
        source="offline",
        status="no_plan",
        input_sha256="x",
        event_sha256="y",
        generated=False,
        extra_json=json.dumps({"case_metadata": {"physical_sha256": "p"}}),
    )
    rows = [
        ResultRow.model_validate({**base, "factor_value": "5"}),
        ResultRow.model_validate({**base, "factor_value": "10"}),
    ]
    result = next(x for x in parameter_comparisons(rows, 20, 1, 3) if x["metric"] == "moved")
    coverage = result["paired_repeats_by_input"][0]
    assert coverage["paired_repeats"] == 0
    assert len(coverage["exclusions"]) == 3
    assert coverage["exclusions"][1]["reason"] == "missing_row"


def test_two_inputs_three_repeats_are_two_independent_pairs() -> None:
    rows = []
    for seed in (1, 2):
        for repeat in range(3):
            for method, value in (("a", 2.0), ("b", 1.0)):
                rows.append(
                    ResultRow(
                        case_id=str(seed),
                        experiment="e1",
                        scale="s",
                        seed=seed,
                        repeat=repeat,
                        factor="method",
                        factor_value="default",
                        severity="none",
                        slot_minutes=5,
                        method=method,
                        source="offline",
                        status="ok",
                        input_sha256=str(repeat),
                        event_sha256="e",
                        generated=True,
                        valid=True,
                        moved=value,
                    )
                )
    rows[-1] = rows[-1].model_copy(update={"valid": False, "status": "invalid"})
    result = next(x for x in comparisons(rows, 20, 1, 3) if x["metric"] == "moved")
    test = result["test"]
    coverage = result["paired_repeats_by_input"]
    assert isinstance(test, dict) and isinstance(coverage, list)
    assert result["pairs"] == 2 and test["n"] == 2
    assert [x["paired_repeats"] for x in coverage] == [3, 2]


def test_repeat_coverage_distinguishes_valid_from_present() -> None:
    from experiments.reporting import repeat_coverage

    base = dict(
        case_id="c",
        experiment="e2",
        scale="s",
        seed=1,
        factor="method",
        factor_value="default",
        severity="light",
        slot_minutes=5,
        source="offline",
        input_sha256="x",
        event_sha256="y",
    )
    rows = [
        ResultRow.model_validate(
            {
                **base,
                "repeat": i,
                "method": method,
                "status": "ok" if valid else "no_plan",
                "generated": valid,
                "valid": True if valid else None,
            }
        )
        for i in range(3)
        for method, valid in [("good", True), ("failed", False)]
    ]
    coverage = repeat_coverage(rows, 3)
    assert coverage["independent_inputs"] == 1 and coverage["attempt_rows"] == 6
    assert coverage["by_method"]["good"] == {"row_complete_inputs": 1, "valid_complete_inputs": 1}
    assert coverage["by_method"]["failed"] == {"row_complete_inputs": 1, "valid_complete_inputs": 0}
