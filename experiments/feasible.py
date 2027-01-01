"""Construct repeatable, independently checked research schedules."""

from datetime import datetime, timezone
import math

import numpy as np
from pydantic import JsonValue
from scheduler_core.axis import TimeAxis
from scheduler_core.models import (
    Assignment,
    BlockedWindow,
    Device,
    Instance,
    Person,
    PersonBlockedWindow,
    Plan,
    Precedence,
    SetupRule,
    Task,
)
from scheduler_core.validate import validate

from .feasible_contracts import BaselineResult, BaselineSettings, fingerprint, plan_identity


def construct_baseline(
    scale: str,
    utilization: float,
    tightness: float,
    seed: int,
    *,
    settings: BaselineSettings,
    decimals: int,
    event_search_limit: int = 100,
) -> BaselineResult:
    """Construct a 5-minute-slot witness without solving or mutating inputs."""
    sizes = {"S": (20, 5, 6), "M": (60, 10, 15), "L": (150, 20, 35)}
    scale = scale.upper()
    if (
        scale not in sizes
        or not 0 < utilization <= 1
        or not 0 <= tightness <= 1
        or isinstance(seed, bool)
        or not isinstance(seed, int)
        or seed < 0
    ):
        raise ValueError("invalid construction parameters")
    if (
        isinstance(event_search_limit, bool)
        or not isinstance(event_search_limit, int)
        or event_search_limit <= 0
    ):
        raise ValueError("invalid event search limit")
    identity_inputs = fingerprint(
        scale, utilization, tightness, seed, settings, decimals, event_search_limit
    )
    n, d, groups = sizes[scale]
    q = settings.alignment_minutes // 5
    rejections: list[dict[str, JsonValue]] = []
    for attempt in range(settings.max_attempts):
        rng = [
            np.random.default_rng(
                np.random.SeedSequence(
                    [
                        seed,
                        ord(scale),
                        round(utilization * 10000),
                        round(tightness * 10000),
                        attempt,
                        i,
                    ]
                )
            )
            for i in range(6)
        ]
        key = int(rng[0].integers(d))
        order = rng[0].permutation(n).tolist()
        k = math.floor(0.3 * n) + 1
        buckets: list[list[int]] = [[] for _ in range(d)]
        buckets[key] = order[:k]
        others = [i for i in range(d) if i != key]
        for j, task in enumerate(order[k:]):
            buckets[others[j % len(others)]].append(task)
        assignments = {}
        devices = [Device(id=f"d{i}", type="machine") for i in range(d)]
        persons = [Person(id=f"p{i}", skills={"operate"}) for i in range(d)]
        ends = []
        durations = {}
        for i, bucket in enumerate(buckets):
            cursor = 0
            for task in bucket:
                duration = q * (max(4, 500 // len(bucket)) + int(rng[1].integers(-2, 3)))
                cursor += q * (1 + int(rng[1].integers(0, 2)))
                tid = f"t{task:03d}"
                assignments[tid] = Assignment(
                    task_id=tid,
                    device_id=f"d{i}",
                    person_id=f"p{i}",
                    start=cursor,
                    end=cursor + duration,
                )
                durations[tid] = duration
                cursor += duration
            ends.append(cursor)
        work = sum(durations.values())
        horizon = q * math.ceil(max(max(ends) + q, work / utilization / d + q) / q)
        target_available = q * round((work / utilization) / q)
        available = d * horizon
        if target_available < sum(ends) or target_available > available:
            rejections.append({"attempt": attempt, "reason": "calendar_capacity"})
            continue
        close = available - target_available
        blocked = []
        for i in rng[3].permutation(d).tolist():
            amount = min(close, horizon - ends[i])
            if amount:
                blocked.append(
                    BlockedWindow(
                        device_id=f"d{i}", start=horizon - amount, end=horizon, kind="CLOSED"
                    )
                )
                close -= amount
        actual = work / target_available
        if close or abs(actual - utilization) > settings.utilization_tolerance:
            rejections.append({"attempt": attempt, "reason": "utilization"})
            continue
        persons = [
            p.model_copy(update={"blocked": [PersonBlockedWindow(start=ends[i], end=horizon)]})
            if ends[i] < horizon
            else p
            for i, p in enumerate(persons)
        ]
        sorted_ids = sorted(assignments, key=lambda t: (assignments[t].start, t))
        group_map = {tid: j % groups for j, tid in enumerate(sorted_ids)}
        edges = []
        for group in range(groups):
            members = [t for t in sorted_ids if group_map[t] == group]
            for a, b in zip(members, members[1:]):
                gap = assignments[b].start - assignments[a].end
                if gap >= 0:
                    edges.append(
                        Precedence(
                            pred=a, succ=b, lag_min=q * int(rng[2].integers(0, gap // q + 1))
                        )
                    )
        tasks = []
        for tid in sorted(assignments):
            assignment = assignments[tid]
            slack = q * math.floor(3 * (1 - tightness) * durations[tid] / q)
            tasks.append(
                Task(
                    id=tid,
                    experiment_id=f"g{group_map[tid]}",
                    type="machine",
                    duration=durations[tid],
                    release=q * int(rng[5].integers(0, (assignment.start - q) // q + 1)),
                    deadline=min(horizon, assignment.end + slack),
                    weight=round(float(rng[4].uniform(0.5, 1.5)), decimals),
                    compatible_devices=[x.id for x in devices],
                    required_skills={"operate"},
                )
            )
        instance = Instance(
            axis=TimeAxis(t0=datetime(2026, 1, 5, tzinfo=timezone.utc), horizon_slots=horizon),
            devices=devices,
            tasks=tasks,
            precedences=edges,
            blocked=blocked,
            persons=persons,
            setups=[SetupRule(device_id=x.id, task_type="machine", slots=q) for x in devices],
        )
        base = Plan(
            id=plan_identity(identity_inputs, attempt),
            assignments=assignments,
        )
        report = validate(instance, base)
        if not report.passed:
            rejections.append(
                {
                    "attempt": attempt,
                    "reason": "validation",
                    "violations": report.model_dump(mode="json")["violations"],
                }
            )
            continue
        slack_ratios = [
            (t.deadline - assignments[t.id].end) / t.duration
            for t in tasks
            if t.deadline is not None
        ]
        depths = {task.id: 0 for task in tasks}
        for edge in sorted(edges, key=lambda edge: assignments[edge.succ].start):
            depths[edge.succ] = max(depths[edge.succ], depths[edge.pred] + 1)
        return BaselineResult(
            instance=instance,
            base=base,
            metadata={
                "requested_seed": seed,
                "attempt": attempt,
                "stream_version": 1,
                "plan_identity_version": 2,
                "identity_inputs": identity_inputs,
                "group_depths": [
                    max((depths[t.id] for t in tasks if t.experiment_id == f"g{i}"), default=0)
                    for i in range(groups)
                ],
                "edge_lags": [
                    {"pred": e.pred, "succ": e.succ, "lag_min": e.lag_min, "lag_max": e.lag_max}
                    for e in edges
                ],
                "key_device": f"d{key}",
                "work": work,
                "available": target_available,
                "target_utilization": utilization,
                "actual_utilization": actual,
                "horizon": horizon,
                "edge_count": len(edges),
                "group_sizes": [
                    sum(t.experiment_id == f"g{i}" for t in tasks) for i in range(groups)
                ],
                "duration_quantiles": [
                    float(x) for x in np.quantile(list(durations.values()), [0, 0.25, 0.5, 0.75, 1])
                ],
                "slack_ratio_quantiles": [
                    float(x) for x in np.quantile(slack_ratios, [0, 0.25, 0.5, 0.75, 1])
                ],
                "deadline_truncations": sum(
                    t.deadline == horizon
                    and assignments[t.id].end + q * math.floor(3 * (1 - tightness) * t.duration / q)
                    > horizon
                    for t in tasks
                ),
                "calendar_closed_fraction": 1 - target_available / (d * horizon),
                "validator_report": report.model_dump(mode="json"),
            },
            rejections=rejections,
            failure=None,
        )
    return BaselineResult(
        instance=None,
        base=None,
        metadata={
            "requested_seed": seed,
            "plan_identity_version": 2,
            "stream_version": 1,
            "identity_inputs": identity_inputs,
        },
        rejections=rejections,
        failure="attempts_exhausted",
    )
