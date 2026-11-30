"""Capacity accounting for calibration diagnostics."""

from scheduler_core.models import Instance, Plan


def open_intervals(horizon: int, windows: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Return the complement of the union of windows within the horizon."""
    merged: list[tuple[int, int]] = []
    for start, end in sorted((max(0, s), min(horizon, e)) for s, e in windows):
        if start >= end:
            continue
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    result = []
    cursor = 0
    for start, end in merged:
        if cursor < start:
            result.append((cursor, start))
        cursor = end
    if cursor < horizon:
        result.append((cursor, horizon))
    return result


def setup_slots(instance: Instance, device_id: str, task_type: str) -> int:
    """Match the validator's maximum-value duplicate setup mapping."""
    return max(
        (r.slots for r in instance.setups if r.device_id == device_id and r.task_type == task_type),
        default=0,
    )


def processing_work(instance: Instance) -> int:
    """Return processing work in demand-weighted device slots."""
    return sum(t.duration * t.demand for t in instance.tasks)


def open_device_capacity(instance: Instance) -> dict[str, int]:
    """Return open demand-weighted slots by device."""
    h = instance.axis.horizon_slots
    return {
        d.id: d.capacity
        * sum(
            e - s
            for s, e in open_intervals(
                h, [(w.start, w.end) for w in instance.blocked if w.device_id == d.id]
            )
        )
        for d in instance.devices
    }


def plan_device_occupancy(instance: Instance, plan: Plan) -> int:
    """Return demand-weighted assigned occupancy including setup."""
    tasks = {t.id: t for t in instance.tasks}
    return sum(
        (
            a.end
            - a.start
            + (
                0
                if tasks[k].status in ("RUNNING", "DONE")
                else setup_slots(instance, a.device_id, tasks[k].type)
            )
        )
        * tasks[k].demand
        for k, a in plan.assignments.items()
    )


def minimum_device_occupancy(instance: Instance) -> int | None:
    """Return the sum of per-task compatible device occupancy lower bounds."""
    devices = {d.id: d for d in instance.devices}
    total = 0
    for task in instance.tasks:
        choices = [
            setup_slots(instance, d, task.type)
            for d in task.compatible_devices
            if d in devices and devices[d].capacity >= task.demand
        ]
        if not choices:
            return None
        total += (task.duration + min(choices)) * task.demand
    return total
