"""Build the complete registered matrix ledger from audited observations only."""

from collections import Counter
from typing import Any

from experiments.calibration.matrix_registry import LEVELS, registry


def ledger(observations: list[dict[str, Any]]) -> dict[str, Any]:
    """Merge unique audited cells into all 810 cells and 2430 event placeholders.

    An absent observation is pending, never inferred from a prior run or historical count.
    """
    expected = registry()
    by_id = {cell["case_id"]: cell for cell in expected}
    seen: dict[str, dict[str, Any]] = {}
    for item in observations:
        if set(item) != {"case_id", "initial_status", "events", "source"}:
            raise ValueError("invalid observation fields")
        cid = item["case_id"]
        if cid not in by_id or cid in seen:
            raise ValueError(f"unexpected or duplicate observation: {cid}")
        if not isinstance(item["initial_status"], str) or not item["initial_status"]:
            raise ValueError("missing initial status")
        if not isinstance(item["source"], str) or not item["source"]:
            raise ValueError("missing source")
        if not isinstance(item["events"], dict) or set(item["events"]) != set(LEVELS):
            raise ValueError("missing event levels")
        if any(not isinstance(value, str) or not value for value in item["events"].values()):
            raise ValueError("missing event status")
        seen[cid] = item
    cells, rows = [], []
    for registered in expected:
        item = seen.get(registered["case_id"])  # type: ignore[assignment]
        initial = item["initial_status"] if item else "PENDING"
        events = item["events"] if item else dict.fromkeys(LEVELS, "PENDING")
        source = item["source"] if item else None
        cells.append({**registered, "status": initial, "events": events, "source": source})
        for level in LEVELS:
            rows.append(
                {
                    "case_id": registered["case_id"],
                    "severity": level,
                    "status": events[level],
                    "source": source,
                }
            )
    return {
        "schema_version": 1,
        "cells": cells,
        "rows": rows,
        "summary": {
            "cell_denominator": len(cells),
            "event_denominator": len(rows),
            "initial_status": dict(Counter(c["status"] for c in cells)),
            "event_status": dict(Counter(r["status"] for r in rows)),
        },
    }


def reconstructed(paths: dict[str, Any]) -> list[dict[str, Any]]:
    """Read the 63 already-audited R3, S1 and S2 source records."""
    from experiments.calibration.s1_records import read_evidence
    from scheduler_core.io.artifacts import Run

    root = paths["root"]
    results: list[dict[str, Any]] = []
    cert = Run(root, paths["s0_certified"])
    for entry in read_evidence(cert, "certified/index.json")["cases"]:
        if entry["gradient"] != "R3":
            continue
        cid = f"{entry['scale'].lower()}-{entry['seed']}-u60-t25"
        results.append(
            {
                "case_id": cid,
                "initial_status": entry["baseline"]["status"],
                "events": {level: entry["events"][level]["status"] for level in LEVELS},
                "source": str(paths["s0_certified"]),
            }
        )
    for key in ("s1", "s2"):
        run = Run(root, paths[key])
        for entry in read_evidence(run, "coverage/index.json")["cells"]:
            cid = entry["case_id"] + ("-t25" if key == "s1" else "")
            link = entry["outcome"]
            outcome = read_evidence(run, link["path"], link["sha256"])
            results.append(
                {
                    "case_id": cid,
                    "initial_status": outcome["initial"]["status"],
                    "events": {level: outcome["events"][level]["status"] for level in LEVELS},
                    "source": str(paths[key]),
                }
            )
    if len(results) != 63 or len({item["case_id"] for item in results}) != 63:
        raise ValueError("reconstructed coordinate coverage mismatch")
    return results


def main() -> None:
    import argparse
    import json
    from pathlib import Path
    from experiments.calibration.matrix_audit import _audit
    from experiments.calibration.matrix_source_session import _SourceSession

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--coverage-run", type=Path, action="append", default=[])
    parser.add_argument("--root", type=Path, default=Path("artifacts"))
    args = parser.parse_args()
    session = _SourceSession(args.sources)
    with session.mirror_paths() as paths:
        observations = reconstructed(paths)
        for row in observations:
            row["source"] = str(
                session.paths["root"] / Path(row["source"]).relative_to(paths["root"])
            )
    for run in args.coverage_run:
        observations.extend(_audit(args.root, run, session)["observations"])
    session.finish()
    print(json.dumps(ledger(observations), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
