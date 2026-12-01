"""Deterministic outage candidates and independent recovery certification."""

from itertools import combinations
from datetime import datetime, timezone
from typing import Any

from experiments.cases import _post
from experiments.contracts import Case
from experiments.events import direct_affected
from scheduler_core.models import DeviceOutage, Plan
from scheduler_core.validate import validate


def matches(severity: str, hit: int, waiting: int) -> bool:
    """Classify processing hits using exact integer boundaries."""
    if hit <= 0:
        return False
    count = 100 * hit
    return (
        (severity == "light" and count < 10 * waiting)
        or (severity == "medium" and 10 * waiting <= count <= 30 * waiting)
        or (severity == "heavy" and count > 30 * waiting)
    )


def candidates(base: Plan, regions: list[dict[str, Any]]) -> list[DeviceOutage]:
    """Return unique region-contained windows ordered by width and coordinates."""
    windows: set[tuple[str, int, int]] = set()
    for region in regions:
        device, left, right = region["device_id"], region["start"], region["end"]
        points = {left, right}
        for item in base.assignments.values():
            if item.device_id == device:
                for value in (item.start, item.end, item.start + 1):
                    if left <= value <= right:
                        points.add(value)
        windows.update((device, start, end) for start, end in combinations(sorted(points), 2))
    return [
        DeviceOutage(type="DEVICE_OUTAGE", device_id=device, start=start, end=end)
        for device, start, end in sorted(windows, key=lambda x: (x[2] - x[1], *x))
    ]


def certify_event(
    case: Case,
    regions: list[dict[str, Any]],
    witnesses: list[Plan],
    severity: str,
    limit: int,
    deadline: datetime | None = None,
) -> dict[str, Any]:
    """Freeze first classified window with a valid post-event witness."""
    if case.base is None:
        raise ValueError("baseline required")
    classified = 0
    scanned = 0
    rejected = 0
    attempts: list[dict[str, Any]] = []
    for event in candidates(case.base, regions)[:limit]:
        if deadline is not None and datetime.now(timezone.utc) >= deadline:
            return {
                "status": "BUDGET_EXHAUSTED",
                "scanned": scanned,
                "rejections": rejected,
                "attempts": attempts,
            }
        scanned += 1
        hit, waiting = direct_affected(case.base, case.instance, event)
        if not matches(severity, hit, waiting):
            continue
        classified += 1
        post = _post(case, event)
        for witness in witnesses:
            witness = witness.model_copy(update={"parent_id": case.base.id})
            report = validate(post.instance, witness, base=case.base, context=post.context)
            if report.passed:
                return {
                    "status": "certified",
                    "hit": hit,
                    "waiting": waiting,
                    "scanned": scanned,
                    "rejections": rejected,
                    "event": event,
                    "witness": witness,
                    "validation": report,
                    "case": post,
                    "attempts": attempts,
                }
            rejected += 1
            attempts.append(
                {
                    "event": event.model_dump(mode="json"),
                    "witness_id": witness.id,
                    "validation": report.model_dump(mode="json"),
                }
            )
    return {
        "status": "WITNESS_NOT_FOUND" if classified else "SEVERITY_NOT_REALIZED",
        "scanned": scanned,
        "rejections": rejected,
        "attempts": attempts,
    }
