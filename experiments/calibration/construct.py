"""Pure reconstruction of the three historical pilot instances."""

import math
from typing import cast

from scheduler_core.generate import generate_instance
from scheduler_core.models import Assignment, BlockedWindow, Instance, Plan, Precedence


def reconstruct(scale: str) -> tuple[Instance, Plan, Plan]:
    """Reconstruct seed 0 input and reference plans; perform no IO or solve."""
    orig = generate_instance(scale, 0.6, 0.25, 0)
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
