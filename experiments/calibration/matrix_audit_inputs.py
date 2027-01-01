"""Read audited reconstructed physical inputs without exposing witness evidence."""

from pathlib import Path
from typing import Any

from experiments.calibration.matrix_source_session import _SourceSession
from experiments.calibration.matrix_registry import LEVELS
from experiments.calibration.matrix_audit_evidence import event_now
from experiments.calibration.s0_audit import check_cases, read_json
from experiments.calibration.s1_records import S1Cell, read_evidence
from scheduler_core.io.artifacts import Run


def audited_reconstructed(sources: Path) -> list[dict[str, Any]]:
    """Audit the four archives and return the 63 witness-free physical inputs."""
    return audited_matrix_inputs(sources, Path("artifacts"), [])


def audited_matrix_inputs(sources: Path, root: Path, coverages: list[Path]) -> list[dict[str, Any]]:
    """Read both cohorts after one audit of the shared reconstructed sources."""
    from experiments.calibration.matrix_audit import _audit

    session = _SourceSession(sources)
    with session.mirror_paths() as paths:
        result = _read_reconstructed(paths)
    for coverage in coverages:
        _audit(root, coverage, session, result)
    session.finish()
    return result


def _read_reconstructed(paths: dict[str, Path]) -> list[dict[str, Any]]:
    root = paths["root"]
    records = check_cases(paths["s0_cases"], read_json(paths["s0_cases"], "cases/index.json"))
    cert = Run(root, paths["s0_certified"])
    result = []
    for entry in read_evidence(cert, "certified/index.json")["cases"]:
        if entry["gradient"] != "R3":
            continue
        source = records[entry["case_id"]]
        link = entry["baseline"]
        baseline = None
        if link["status"] == "certified":
            saved = read_evidence(cert, link["path"], link["sha256"])
            baseline = saved["result"]["plan"]
        events = {}
        for level in LEVELS:
            event_link = entry["events"][level]
            event = None
            if event_link["status"] == "certified":
                event = read_evidence(cert, event_link["path"], event_link["sha256"])["event"]
            now = None
            if event is not None:
                if source["instance"] is None or baseline is None:
                    raise ValueError("event without certified input")
                now = event_now(
                    source["instance"],
                    baseline,
                    event,
                    entry["case_id"],
                    level,
                    entry["scale"],
                    entry["seed"],
                )
            events[level] = {"status": event_link["status"], "event": event, "now": now}
        instance = source["instance"]
        result.append(
            {
                "case_id": f"{entry['scale'].lower()}-{entry['seed']}-u60-t25",
                "initial_status": link["status"],
                "instance": instance,
                "baseline": baseline,
                "events": events,
                "initial_now": instance["now"] if instance is not None else None,
            }
        )
    for key in ("s1", "s2"):
        run = Run(root, paths[key])
        for entry in read_evidence(run, "coverage/index.json")["cells"]:
            link = entry["cell"]
            raw = read_evidence(run, link["path"], link["sha256"])
            cell = S1Cell.model_validate(raw["cell"] if key == "s2" else raw)
            link = entry["outcome"]
            outcome = read_evidence(run, link["path"], link["sha256"])
            initial = outcome["initial"]
            baseline = initial["result"]["plan"] if initial["status"] == "certified" else None
            events = {}
            for level in LEVELS:
                row = outcome["events"][level]
                event = row.get("event") if row["status"] == "ACCEPTED" else None
                now = None
                if event is not None:
                    if cell.instance is None or baseline is None:
                        raise ValueError("event without certified input")
                    now = event_now(
                        cell.instance.model_dump(mode="json"),
                        baseline,
                        event,
                        entry["case_id"],
                        level,
                        cell.scale,
                        cell.seed,
                    )
                events[level] = {"status": row["status"], "event": event, "now": now}
            result.append(
                {
                    "case_id": entry["case_id"] + ("-t25" if key == "s1" else ""),
                    "initial_status": initial["status"],
                    "instance": cell.instance.model_dump(mode="json") if cell.instance else None,
                    "baseline": baseline,
                    "events": events,
                    "initial_now": cell.instance.now if cell.instance else None,
                }
            )
    if len(result) != 63 or len({item["case_id"] for item in result}) != 63:
        raise ValueError("reconstructed input coverage mismatch")
    return result
