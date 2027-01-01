"""Retiming initial instances onto a common physical-time grid for E5."""

from dataclasses import dataclass
from typing import TypeVar

from scheduler_core.models import (
    DeviceOutage,
    Event,
    Instance,
    Plan,
    Precedence,
    Task,
    TaskOverrun,
    Window,
)


@dataclass(frozen=True)
class _Grid:
    source: int
    target: int

    def __post_init__(self) -> None:
        if type(self.source) is not int or type(self.target) is not int:
            raise ValueError("slot lengths must be positive integers")
        if min(self.source, self.target) < 1:
            raise ValueError("slot lengths must be positive integers")

    def lower(self, slots: int) -> int:
        return (slots * self.source + self.target - 1) // self.target

    def upper(self, slots: int) -> int:
        return slots * self.source // self.target


_Window = TypeVar("_Window", bound=Window)


def _window(window: _Window, grid: _Grid, limit: int | None = None) -> _Window | None:
    start = grid.upper(window.start)
    end = grid.lower(window.end)
    if limit is not None:
        end = min(limit, end)
    if start >= end:
        return None
    return window.model_copy(deep=True, update={"start": start, "end": end})


def _task(task: Task, grid: _Grid) -> Task:
    return task.model_copy(
        deep=True,
        update={
            "duration": grid.lower(task.duration),
            "release": grid.lower(task.release),
            "deadline": grid.upper(task.deadline) if task.deadline is not None else None,
        },
    )


def _precedence(edge: Precedence, grid: _Grid) -> Precedence:
    lower = grid.lower(edge.lag_min)
    upper = grid.upper(edge.lag_max) if edge.lag_max is not None else None
    if upper is not None and lower > upper:
        raise ValueError(f"precedence lag has no slot representation: {edge.pred} -> {edge.succ}")
    return edge.model_copy(update={"lag_min": lower, "lag_max": upper})


def convert_slots(instance: Instance, slot_minutes: int) -> Instance:
    """Retain UTC origin and never increase the physical planning horizon.

    Round durations, release times and minimum lags up, deadlines and maximum
    lags down, and blocked intervals outward within complete target slots.
    Clipping removes only the unrepresentable tail of the physical horizon.
    """
    grid = _Grid(instance.axis.slot_minutes, slot_minutes)
    if grid.source == grid.target:
        return instance.model_copy(deep=True)
    if any(task.status != "PENDING" for task in instance.tasks) or any(
        window.kind == "RUNNING" for window in instance.blocked
    ):
        raise ValueError("retiming requires an initial instance without execution evidence")

    horizon = grid.upper(instance.axis.horizon_slots)
    now = grid.lower(instance.now)
    if horizon == 0 or now >= horizon:
        raise ValueError("physical cutoff leaves no complete slots at the requested granularity")
    axis = instance.axis.model_copy(update={"slot_minutes": slot_minutes, "horizon_slots": horizon})
    blocked = [mapped for window in instance.blocked if (mapped := _window(window, grid, horizon))]
    persons = []
    for person in instance.persons:
        windows = [
            mapped_person
            for window in person.blocked
            if (mapped_person := _window(window, grid, horizon))
        ]
        persons.append(person.model_copy(deep=True, update={"blocked": windows}))

    return instance.model_copy(
        deep=True,
        update={
            "axis": axis,
            "now": now,
            "tasks": [_task(task, grid) for task in instance.tasks],
            "precedences": [_precedence(edge, grid) for edge in instance.precedences],
            "blocked": blocked,
            "setups": [
                setup.model_copy(update={"slots": grid.lower(setup.slots)})
                for setup in instance.setups
            ],
            "persons": persons,
        },
    )


def convert_event(
    event: Event, source_minutes: int, target_minutes: int, *, target_horizon: int | None = None
) -> Event:
    """Map the same physical disturbance to the requested grid."""
    grid = _Grid(source_minutes, target_minutes)
    if isinstance(event, DeviceOutage):
        outage = _window(event, grid, target_horizon)
        if outage is None:
            raise ValueError("outage has no representation inside the target horizon")
        return outage
    if isinstance(event, TaskOverrun):
        return event.model_copy(update={"new_end": grid.lower(event.new_end)})
    return event.model_copy(
        deep=True,
        update={
            "tasks": [_task(task, grid) for task in event.tasks],
            "precedences": [_precedence(edge, grid) for edge in event.precedences],
        },
    )


def rescale_window(window_slots: int, source_minutes: int, target_minutes: int) -> int:
    """Round a physical neighborhood width up to retain its full extent."""
    if type(window_slots) is not int or window_slots < 0:
        raise ValueError("window_slots must be a nonnegative integer")
    return _Grid(source_minutes, target_minutes).lower(window_slots)


def convert_baseline_plan(base: Plan, source_minutes: int, target_minutes: int) -> Plan:
    """Map assignment boundaries exactly to another physical grid without mutation."""
    grid = _Grid(source_minutes, target_minutes)
    assignments = {}
    for key, assignment in base.assignments.items():
        if any(value * grid.source % grid.target for value in (assignment.start, assignment.end)):
            raise ValueError("assignment boundary is not representable on target grid")
        assignments[key] = assignment.model_copy(
            update={
                "start": assignment.start * grid.source // grid.target,
                "end": assignment.end * grid.source // grid.target,
            }
        )
    return base.model_copy(deep=True, update={"assignments": assignments})
