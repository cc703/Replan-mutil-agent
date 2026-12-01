"""Deterministic reference construction for S0 calibration."""

import math
from typing import cast

from scheduler_core.generate import generate_instance
from scheduler_core.models import Assignment, BlockedWindow, Instance, Plan, Precedence


def reconstruct_r0(scale: str, seed: int) -> tuple[Instance, Plan, Plan]:
    """Reconstruct R0 using the historical formula, generalized to seed."""
    orig = generate_instance(scale, 0.6, 0.25, seed)
    tasks = {t.id: t for t in orig.tasks}
    remaining = set(tasks)
    order = []
    incoming: dict[str, list[Precedence]] = {t: [] for t in tasks}
    for e in orig.precedences:
        incoming[e.succ].append(e)
    while remaining:
        ready = sorted(t for t in remaining if all(e.pred not in remaining for e in incoming[t]))
        t = ready[0]
        order.append(t)
        remaining.remove(t)
    k = math.ceil(2 * len(order) / 3)
    critical = set(order[:k])
    dev = orig.devices
    lag = max([e.lag_min for e in orig.precedences] or [0])
    width = k * (3 + lag)
    assignments: dict[str, Assignment] = {}
    cursor = width
    for i, tid in enumerate(order):
        dur = 3 if tid in critical else 18
        device = dev[0].id if tid in critical else dev[1 + (i - k) % (len(dev) - 1)].id
        if i == k:
            cursor = 3 * width + 1
        cursor = max(
            cursor, max((assignments[e.pred].end + e.lag_min for e in incoming[tid]), default=0)
        )
        assignments[tid] = Assignment(task_id=tid, device_id=device, start=cursor, end=cursor + dur)
        cursor += dur
    newtasks = []
    for tid in order:
        a = assignments[tid]
        release = 0 if tid in critical else a.start
        newtasks.append(
            tasks[tid].model_copy(
                update={
                    "duration": a.end - a.start,
                    "release": release,
                    "deadline": release + math.ceil(3.25 * (a.end - release)),
                    "compatible_devices": [a.device_id],
                    "demand": 1,
                    "required_skills": set(),
                    "requires_person": False,
                    "weight": max(0.001, round(tasks[tid].weight, 3))
                    if tasks[tid].weight > 0
                    else 0.0,
                }
            )
        )
    horizon = max(cast(int, t.deadline) for t in newtasks) + 1
    intervals: dict[str, list[tuple[int, int]]] = {d.id: [] for d in dev}
    intervals[dev[0].id] = [(width, 2 * width), (2 * width + 1, 3 * width + 1)]
    for tid in order[k:]:
        a = assignments[tid]
        intervals[a.device_id].append((a.start, a.end))
    work = sum(t.duration for t in newtasks)
    capacity = sum(b - a for v in intervals.values() for a, b in v)
    target = round(work / 0.6)
    for d in dev[1:]:
        if capacity >= target:
            break
        tail = max([b for a, b in intervals[d.id]] or [3 * width + 1])
        extra = min(target - capacity, horizon - tail)
        if extra > 0:
            intervals[d.id].append((tail, tail + extra))
            capacity += extra
    blocked = []
    for d in dev:
        pos = 0
        for start, b in sorted(intervals[d.id]):
            if start > pos:
                blocked.append(BlockedWindow(device_id=d.id, kind="CLOSED", start=pos, end=start))
            pos = max(pos, b)
        if pos < horizon:
            blocked.append(BlockedWindow(device_id=d.id, kind="CLOSED", start=pos, end=horizon))
    inst = orig.model_copy(
        update={
            "axis": orig.axis.model_copy(update={"horizon_slots": horizon}),
            "devices": [d.model_copy(update={"capacity": 1}) for d in dev],
            "tasks": newtasks,
            "blocked": blocked,
            "persons": [],
            "setups": [],
        }
    )
    ref = Plan(id="reference", assignments=assignments)
    shifted = {
        tid: (
            a.model_copy(update={"start": a.start + width + 1, "end": a.end + width + 1})
            if tid in critical
            else a
        )
        for tid, a in assignments.items()
    }
    alt = Plan(id="alternate", assignments=shifted)
    return inst, ref, alt


def topological_order(instance: Instance) -> list[str]:
    """Return lexicographically minimal ready-task order."""
    remaining = {task.id for task in instance.tasks}
    incoming: dict[str, list[str]] = {tid: [] for tid in remaining}
    for edge in instance.precedences:
        incoming[edge.succ].append(edge.pred)
    order: list[str] = []
    while remaining:
        ready = sorted(t for t in remaining if all(p not in remaining for p in incoming[t]))
        if not ready:
            raise ValueError("precedence cycle")
        order.append(ready[0])
        remaining.remove(ready[0])
    return order


def _earliest(
    start: int,
    duration: int,
    setup: int,
    device_windows: list[tuple[int, int]],
    person_windows: list[tuple[int, int]],
    limit: int,
) -> int | None:
    """Find the first processing start with legal device and person intervals."""
    start = max(start, setup)
    while start + duration <= limit:
        next_start = start
        for begin, end in device_windows:
            if begin >= start + duration:
                break
            if end > start - setup:
                next_start = max(next_start, end + setup)
        for begin, end in person_windows:
            if begin >= start + duration:
                break
            if end > start:
                next_start = max(next_start, end)
        if next_start == start:
            return start
        start = next_start
    return None


def place_task(
    instance: Instance,
    task_id: str,
    device_id: str,
    duration: int,
    lower: int,
    device_windows: dict[str, list[tuple[int, int]]],
    use_persons: bool,
    limit: int,
) -> Assignment:
    """Place a task at earliest legal time, breaking personnel ties by ID."""
    from experiments.calibration.occupancy import setup_slots

    task = next(t for t in instance.tasks if t.id == task_id)
    setup = setup_slots(instance, device_id, task.type)
    persons = (
        sorted(
            (p for p in instance.persons if task.required_skills <= p.skills), key=lambda p: p.id
        )
        if use_persons and task.needs_person
        else []
    )
    if use_persons and task.needs_person and not persons:
        raise ValueError(f"NO_SKILLED_PERSON:{task_id}")
    candidates: list[tuple[int, str | None]] = []
    for person in persons:
        start = _earliest(
            lower,
            duration,
            setup,
            device_windows[device_id],
            sorted((w.start, w.end) for w in person.blocked),
            limit,
        )
        if start is not None:
            candidates.append((start, person.id))
    if not persons:
        start = _earliest(lower, duration, setup, device_windows[device_id], [], limit)
        if start is not None:
            candidates.append((start, None))
    if not candidates:
        raise ValueError(f"NO_PLACEMENT:{task_id}")
    start, person_id = min(candidates, key=lambda item: (item[0], item[1] or ""))
    return Assignment(
        task_id=task_id, device_id=device_id, start=start, end=start + duration, person_id=person_id
    )


def place_pair(
    instance: Instance,
    order: list[str],
    offset: int,
    device_windows: dict[str, list[tuple[int, int]]],
    use_persons: bool,
    limit: int,
) -> tuple[Plan, Plan, list[dict[str, int | str]]]:
    """Place two serial hotspot regions and their shared serial tail."""
    from experiments.calibration.occupancy import setup_slots

    k = math.ceil(2 * len(order) / 3)
    devices = instance.devices
    incoming: dict[str, list[Precedence]] = {tid: [] for tid in order}
    for edge in instance.precedences:
        incoming[edge.succ].append(edge)
    plans: list[dict[str, Assignment]] = [{}, {}]
    regions: list[dict[str, int | str]] = []
    cursor = offset
    tasks = {t.id: t for t in instance.tasks}
    for assignments in plans:
        starts: list[int] = []
        for tid in order[:k]:
            setup = setup_slots(instance, devices[0].id, tasks[tid].type)
            lower = max(
                cursor + setup,
                max((assignments[e.pred].end + e.lag_min for e in incoming[tid]), default=0),
            )
            a = place_task(
                instance, tid, devices[0].id, 3, lower, device_windows, use_persons, limit
            )
            assignments[tid] = a
            starts.append(a.start - setup)
            cursor = a.end
        regions.append({"device_id": devices[0].id, "start": min(starts), "end": cursor})
        cursor += 1
    for i, tid in enumerate(order[k:]):
        did = devices[1 + i % (len(devices) - 1)].id
        setup = setup_slots(instance, did, tasks[tid].type)
        lower = max(
            cursor + setup,
            max((plan[e.pred].end + e.lag_min for e in incoming[tid] for plan in plans), default=0),
        )
        a = place_task(instance, tid, did, 18, lower, device_windows, use_persons, limit)
        for plan in plans:
            plan[tid] = a
        cursor = a.end
    return (
        Plan(id="reference", assignments=plans[0]),
        Plan(id="alternate", assignments=plans[1]),
        regions,
    )
