"""Preserve donor calendars and cap the controlled pilot's open capacity."""

from fractions import Fraction

from scheduler_core.generation.params import GeneratorParams
from scheduler_core.generation.resources import selected
from scheduler_core.generation.rng import streams
from scheduler_core.generation.timing import closed_windows
from scheduler_core.models import BlockedWindow, Instance, Plan

from .occupancy import open_intervals, setup_slots


class CapacityTargetError(ValueError):
    """The required reservations and the registered capacity cannot coexist."""


def source_calendar(
    source: Instance, seed: int, horizon: int
) -> tuple[list[BlockedWindow], tuple[str, ...]]:
    """Replay the donor's periodic closures and preserve its maintenance windows."""
    params = GeneratorParams()
    indices = selected(
        len(source.devices), params.closed_calendar_fraction, streams(seed)["calendars"]
    )
    closed = {source.devices[index].id for index in indices}
    original = [window for window in source.blocked if window.kind == "CLOSED"]
    if closed_windows(source.axis.horizon_slots, source.devices, closed) != original:
        raise ValueError("periodic calendar replay differs from the source instance")
    maintenance = [window.model_copy() for window in source.blocked if window.kind == "MAINT"]
    return closed_windows(horizon, source.devices, closed) + maintenance, tuple(sorted(closed))


def target_capacity(work: int) -> int:
    """Choose the nearest attainable processing utilization to three fifths."""
    if work <= 0:
        raise ValueError("processing work must be positive")
    floor = 5 * work // 3
    return min(
        (floor, floor + 1),
        key=lambda capacity: (abs(Fraction(work, capacity) - Fraction(3, 5)), capacity),
    )


def _witness_windows(
    instance: Instance, reference: Plan, alternate: Plan
) -> dict[str, list[tuple[int, int]]]:
    reservations: dict[str, list[tuple[int, int]]] = {device.id: [] for device in instance.devices}
    tasks = {task.id: task for task in instance.tasks}
    for plan in (reference, alternate):
        for task_id, assignment in plan.assignments.items():
            setup = setup_slots(instance, assignment.device_id, tasks[task_id].type)
            reservations[assignment.device_id].append((assignment.start - setup, assignment.end))
    return reservations


def calibrated_calendar(
    instance: Instance, reference: Plan, alternate: Plan, target: int
) -> list[BlockedWindow]:
    """Keep both witnesses open and fill the remaining budget outside the first device.

    The caller supplies the final horizon and only source calendar windows.
    Devices have unit capacity in this controlled family. Returned windows
    include both the source windows and the controlled closures.
    """
    if not instance.devices or any(device.capacity != 1 for device in instance.devices):
        raise ValueError("the controlled calendar requires unit-capacity devices")
    horizon = instance.axis.horizon_slots
    reserved = _witness_windows(instance, reference, alternate)
    source = {
        device.id: [(w.start, w.end) for w in instance.blocked if w.device_id == device.id]
        for device in instance.devices
    }
    available: dict[str, list[tuple[int, int]]] = {}
    used = 0
    for device, windows in reserved.items():
        allowed = open_intervals(horizon, source[device])
        if any(not any(a <= left < right <= b for a, b in allowed) for left, right in windows):
            raise ValueError("a witness reservation intersects a source calendar closure")
        available[device] = open_intervals(horizon, source[device] + windows)
        used += sum(
            right - left
            for left, right in open_intervals(horizon, open_intervals(horizon, windows))
        )

    remaining = target - used
    if remaining < 0:
        raise CapacityTargetError("witness reservations exceed the open capacity target")
    hotspot = instance.devices[0].id
    for device in sorted(reserved.keys() - {hotspot}):
        for start, end in available[device]:
            if not remaining:
                break
            length = min(remaining, end - start)
            reserved[device].append((start, start + length))
            remaining -= length
    if remaining:
        raise CapacityTargetError("source calendars leave insufficient open capacity")
    return list(instance.blocked) + [
        BlockedWindow(device_id=device, kind="CLOSED", start=start, end=end)
        for device in sorted(reserved)
        for start, end in open_intervals(horizon, reserved[device])
    ]
