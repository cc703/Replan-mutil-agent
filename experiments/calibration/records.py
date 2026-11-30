"""Checks for saved experiment records without running methods."""

from typing import Any

from experiments.contracts import Case, MethodResult, ResultRow
from experiments.metrics import measure


def check_record(data: dict[str, Any]) -> tuple[Case, ResultRow]:
    """Revalidate a saved plan and recompute its row from the saved Case."""
    if set(data) != {"case", "result", "row"}:
        raise ValueError("unexpected record fields")
    case = Case.model_validate(data["case"])
    result = MethodResult.model_validate(data["result"])
    row = ResultRow.model_validate(data["row"])
    if row.source != "offline":
        raise ValueError("historical record source must be offline")
    actual = measure(case, row.method, result, source=row.source)
    if actual != row:
        raise ValueError(f"record mismatch: {case.case_id}/{row.method}")
    if result.plan is not None and actual.valid is not True:
        raise ValueError(f"invalid plan: {case.case_id}/{row.method}")
    return case, row
