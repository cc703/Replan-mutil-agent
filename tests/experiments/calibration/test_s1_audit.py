from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

from experiments.calibration.s1_audit import check_index, check_rows
from experiments.calibration.s1_config import cell_id, load_config, preregistered


def test_index_requires_order_and_canonical_links() -> None:
    config = load_config(Path("experiments/configs/calibration/s1_v1.yaml"))
    scope = preregistered(config)
    links = []
    for scale, seed, target in scope:
        cid = cell_id(scale, seed, target)
        links.append(
            {
                "case_id": cid,
                **{
                    kind: {"path": f"coverage/{kind}s/{cid}.json", "sha256": "abc"}
                    for kind in ("cell", "outcome")
                },
            }
        )
    index: dict[str, Any] = {"schema_version": 1, "cells": links}
    check_index(index, scope)
    missing = deepcopy(index)
    missing["cells"].pop()
    reordered = deepcopy(index)
    reordered["cells"].reverse()
    escaped = deepcopy(index)
    escaped["cells"][0]["cell"]["path"] = "../escape"
    for broken in (missing, reordered, escaped):
        with pytest.raises(ValueError):
            check_index(broken, scope)


def test_rows_reject_missing_duplicate_and_tampered() -> None:
    rows = [{"case_id": str(n), "status": "NOT_RUN"} for n in range(54)]
    check_rows(rows, rows.copy())
    for broken in (rows[:-1], rows[:-1] + rows[:1], [{**r, "status": "ACCEPTED"} for r in rows]):
        with pytest.raises(ValueError):
            check_rows(broken, rows)
