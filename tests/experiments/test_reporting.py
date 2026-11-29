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
