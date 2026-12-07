from copy import deepcopy
from typing import Any

import pytest

from experiments.calibration.s1_records import S1Cell
from experiments.calibration.s2_audit import check_index, check_initial, check_scanned
from experiments.calibration.s2_config import cell_id, preregistered


def test_index_rejects_missing_duplicate_reordered_and_wrong_links() -> None:
    links = []
    for load, tightness, scale, seed in preregistered():
        cid = cell_id(load, tightness, scale, seed)
        links.append(
            {
                "case_id": cid,
                **{
                    kind: {"path": f"coverage/{kind}s/{cid}.json", "sha256": "x"}
                    for kind in ("cell", "outcome")
                },
            }
        )
    index: dict[str, Any] = {"schema_version": 1, "cells": links}
    check_index(index)
    missing = deepcopy(index)
    missing["cells"].pop()
    duplicate = deepcopy(index)
    duplicate["cells"][1] = duplicate["cells"][0]
    swapped = deepcopy(index)
    swapped["cells"].reverse()
    wrong = deepcopy(index)
    wrong["cells"][0]["cell"]["path"] = wrong["cells"][1]["cell"]["path"]
    for broken in (missing, duplicate, swapped, wrong):
        with pytest.raises(ValueError):
            check_index(broken)


def test_initial_status_distinguishes_unresolved_and_contradiction() -> None:
    cell = S1Cell.model_construct()
    unknown = {
        "status": "UNKNOWN",
        "result": {"status": "UNKNOWN", "plan": None},
        "validation": None,
    }
    assert check_initial(unknown, cell) is None
    contradiction = {
        "status": "INFEASIBLE",
        "result": {"status": "INFEASIBLE", "plan": None},
        "validation": None,
    }
    with pytest.raises(ValueError, match="contradicts"):
        check_initial(contradiction, cell)
    unknown["status"] = "certified"
    with pytest.raises(ValueError):
        check_initial(unknown, cell)


def test_budget_requires_strict_unfinished_integer_prefix() -> None:
    check_scanned(0, 34192, 50000, True)
    check_scanned(34191, 34192, 50000, True)
    check_scanned(49999, 60000, 50000, True)
    check_scanned(34192, 34192, 50000, False)
    for scanned, count, limit in [
        (34192, 34192, 50000),
        (50000, 60000, 50000),
        (True, 34192, 50000),
        (0, 0, 50000),
    ]:
        with pytest.raises(ValueError):
            check_scanned(scanned, count, limit, True)
    with pytest.raises(ValueError):
        check_scanned(False, 10, 50000, False)
