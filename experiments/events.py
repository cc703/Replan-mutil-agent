"""Build paired synthetic disturbances from the fixed initial schedule."""

from collections.abc import Iterator

from scheduler_core.models import DeviceOutage, Instance, Plan


def _windows(base: Plan, instance: Instance, severity: str) -> Iterator[tuple[str, int, int]]:
    devices = sorted(device.id for device in instance.devices)
    per_device = {
        device: sorted(
            (assignment.start, assignment.end)
            for assignment in base.assignments.values()
            if assignment.device_id == device and assignment.end > instance.now
        )
        for device in devices
    }
    horizon = instance.axis.horizon_slots
    if severity == "heavy":
        for device in sorted(devices, key=lambda item: (-len(per_device[item]), item)):
            yield device, instance.now, horizon
    if severity == "light":
        for device, intervals in per_device.items():
            for start, _ in intervals:
                left = max(instance.now, start)
                yield device, left, min(horizon, left + 1)
    target = 20 if severity == "medium" else 35
    widths = sorted(
        range(1, len(base.assignments) + 1),
        key=lambda count: abs(count - target * len(base.assignments) / 100),
    )
    for width in widths:
        for device, intervals in per_device.items():
            for index in range(len(intervals) - width + 1):
                start = max(instance.now, intervals[index][0])
                end = min(horizon, max(right for _, right in intervals[index : index + width]))
                yield device, start, end


def direct_affected(base: Plan, instance: Instance, event: DeviceOutage) -> tuple[int, int]:
    """Return the number of directly hit movable assignments and all waiting tasks."""
    waiting = {task.id for task in instance.tasks if task.status in {"PENDING", "SCHEDULED"}}
    affected = sum(
        item.task_id in waiting
        and item.device_id == event.device_id
        and item.start < event.end
        and event.start < item.end
        for item in base.assignments.values()
    )
    return affected, len(waiting)


def select_outage(
    instance: Instance, base: Plan, severity: str, search_limit: int
) -> DeviceOutage | None:
    """Select one event inside the specified direct-impact band, within a fixed search."""
    seen: set[tuple[str, int, int]] = set()
    for device, start, end in _windows(base, instance, severity):
        key = device, start, end
        if start >= end or key in seen:
            continue
        if len(seen) == search_limit:
            break
        seen.add(key)
        event = DeviceOutage(type="DEVICE_OUTAGE", device_id=device, start=start, end=end)
        hit, waiting = direct_affected(base, instance, event)
        affected = 100 * hit
        if hit and (
            (severity == "light" and affected < 10 * waiting)
            or (severity == "medium" and 10 * waiting <= affected <= 30 * waiting)
            or (severity == "heavy" and affected > 30 * waiting)
        ):
            return event
    return None


def rolling_outages(instance: Instance, base: Plan, severity: str) -> list[DeviceOutage]:
    """Fix a schedule of two to five outages before running any method."""
    count = {"light": 2, "medium": 3, "heavy": 5}[severity]
    assignments = sorted(
        (a for a in base.assignments.values() if a.start < instance.axis.horizon_slots),
        key=lambda item: (item.start, item.device_id, item.task_id),
    )
    if len(assignments) < count:
        return []
    events: list[DeviceOutage] = []
    for index in range(count):
        assignment = assignments[index * len(assignments) // count]
        start = max(instance.now, assignment.start)
        duration = max(1, (assignment.end - assignment.start) * (1 if severity == "light" else 2))
        end = min(instance.axis.horizon_slots, start + duration)
        event = DeviceOutage(
            type="DEVICE_OUTAGE", device_id=assignment.device_id, start=start, end=end
        )
        if event not in events:
            events.append(event)
    return events if len(events) == count else []
