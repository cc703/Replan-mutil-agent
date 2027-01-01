"""Deterministic preselected outages for constructive baselines."""

from itertools import islice
from collections.abc import Iterator

from pydantic import JsonValue
from scheduler_core.models import DeviceOutage, Instance, Plan
from simulator.log import content_hash

from .events import direct_affected
from .feasible_contracts import EventBundle


def build_event_bundle(
    instance: Instance, base: Plan, severity: str, *, search_limit: int
) -> EventBundle:
    """Select a severity anchor and a non-overlapping sequence without solving."""
    counts = {"light": 2, "medium": 3, "heavy": 5}
    if severity not in counts or search_limit <= 0:
        raise ValueError("invalid severity or search limit")
    q = 2
    grouped = {
        d.id: sorted(
            (a for a in base.assignments.values() if a.device_id == d.id),
            key=lambda a: (a.start, a.task_id),
        )
        for d in instance.devices
    }

    def candidates() -> Iterator[DeviceOutage]:
        for device in sorted(grouped, key=lambda x: (-len(grouped[x]), x)):
            items = grouped[device]
            widths = (
                [1]
                if severity == "light"
                else sorted(
                    range(1, len(items) + 1),
                    key=lambda x: abs(
                        100 * x - (20 if severity == "medium" else 35) * len(base.assignments)
                    ),
                )
            )
            for width in widths:
                for i in range(len(items) - width + 1):
                    yield DeviceOutage(
                        device_id=device,
                        start=items[i].start,
                        end=items[i].start + q if severity == "light" else items[i + width - 1].end,
                    )

    anchor = None
    examined = 0
    for event in islice(candidates(), search_limit):
        examined += 1
        hit, waiting = direct_affected(base, instance, event)
        if hit and (
            (severity == "light" and 100 * hit < 10 * waiting)
            or (severity == "medium" and 10 * waiting <= 100 * hit <= 30 * waiting)
            or (severity == "heavy" and 100 * hit > 30 * waiting)
        ):
            anchor = event
            break
    if anchor is None:
        return EventBundle(
            anchor=None,
            sequence=[],
            metadata={"candidate_count": examined},
            failure="no_single_event_in_severity_band",
        )
    sequence = [anchor]
    for a in sorted(base.assignments.values(), key=lambda a: (a.start, a.device_id, a.task_id)):
        event = DeviceOutage(device_id=a.device_id, start=a.start, end=min(a.end, a.start + q))
        if any(
            x.device_id == event.device_id and x.start < event.end and event.start < x.end
            for x in sequence
        ):
            continue
        sequence.append(event)
        if len(sequence) == counts[severity]:
            break
    sequence.sort(key=lambda x: (x.start, x.device_id, x.end))
    hit, waiting = direct_affected(base, instance, anchor)
    metadata: dict[str, JsonValue] = {
        "anchor_severity": severity,
        "sequence_count": len(sequence),
        "anchor_index": sequence.index(anchor),
        "candidate_count": examined,
        "hit": hit,
        "waiting": waiting,
        "window_minutes": [
            anchor.start * instance.axis.slot_minutes,
            anchor.end * instance.axis.slot_minutes,
        ],
        "event_hash": content_hash(anchor),
        "instance_hash": content_hash(instance),
        "base_hash": content_hash(base),
        "events": [
            {
                "hit": direct_affected(base, instance, x)[0],
                "waiting": waiting,
                "event_hash": content_hash(x),
            }
            for x in sequence
        ],
    }
    return EventBundle(
        anchor=anchor,
        sequence=sequence if len(sequence) == counts[severity] else [],
        metadata=metadata,
        failure=None if len(sequence) == counts[severity] else "sequence_unavailable",
    )
