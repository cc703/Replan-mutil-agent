"""Pure construction of S0 calibration cases; no solver or file IO."""

import math
from typing import Any

from experiments.calibration.occupancy import (
    open_device_capacity,
    plan_device_occupancy,
    processing_work,
    setup_slots,
)
from experiments.calibration.s0_calendar import (
    CapacityTargetError,
    calibrated_calendar,
    source_calendar,
    target_capacity,
)
from experiments.calibration.s0_config import FAMILY, S0Config, case_id
from experiments.calibration.s0_reference import place_pair, reconstruct_r0, topological_order
from experiments.calibration.s0_schema import S0CaseRecord
from scheduler_core.generate import generate_instance
from scheduler_core.generation.timing import H_MAX_SLOTS
from scheduler_core.models import Instance, Plan
from scheduler_core.validate import validate
from simulator.log import content_hash


def _metrics(instance: Instance, reference: Plan) -> dict[str, Any]:
    work = processing_work(instance)
    occupancy = plan_device_occupancy(instance, reference)
    capacity = sum(open_device_capacity(instance).values())
    return {
        "W_proc": work,
        "W_setup": occupancy - work,
        "W_occ": occupancy,
        "C_net": capacity,
        "processing_ratio": {"numerator": work, "denominator": capacity},
        "occupancy_ratio": {"numerator": occupancy, "denominator": capacity},
    }


def _reports(instance: Instance, reference: Plan, alternate: Plan) -> dict[str, Any]:
    return {
        "reference": validate(instance, reference).model_dump(mode="json"),
        "alternate": validate(instance, alternate).model_dump(mode="json"),
    }


def _task_updates(source: Instance, order: list[str], reference: Plan, gradient: str) -> list[Any]:
    tasks = {t.id: t for t in source.tasks}
    k = math.ceil(2 * len(order) / 3)
    result = []
    for i, tid in enumerate(order):
        original, assignment = tasks[tid], reference.assignments[tid]
        release = 0 if i < k else assignment.start
        deadline = release + (13 * (assignment.end - release) + 3) // 4
        result.append(
            original.model_copy(
                update={
                    "duration": assignment.end - assignment.start,
                    "release": release,
                    "deadline": deadline,
                    "compatible_devices": [assignment.device_id],
                    "demand": 1,
                    "status": "PENDING",
                    "weight": max(0.001, round(original.weight, 3)) if original.weight > 0 else 0.0,
                    "required_skills": original.required_skills if gradient == "R3" else set(),
                    "requires_person": original.requires_person if gradient == "R3" else False,
                }
            )
        )
    return result


def _regions_r0(source: Instance, reference: Plan) -> list[dict[str, Any]]:
    order = topological_order(source)
    k = math.ceil(2 * len(order) / 3)
    lag = max([e.lag_min for e in source.precedences] or [0])
    width = k * (3 + lag)
    return [
        {"device_id": source.devices[0].id, "start": width, "end": 2 * width},
        {"device_id": source.devices[0].id, "start": 2 * width + 1, "end": 3 * width + 1},
    ]


def build_s0_case(scale: str, seed: int, gradient: str, config: S0Config) -> S0CaseRecord:
    """Build a preregistered cell, returning unresolved status on construction failure."""
    if scale not in config.scales or seed not in config.seeds or gradient not in config.gradients:
        raise ValueError("cell is not preregistered")
    source = generate_instance(scale, 0.6, 0.25, seed)
    record = S0CaseRecord(
        case_id=case_id(scale, seed, gradient),
        family=FAMILY,
        gradient=gradient,
        scale=scale,
        seed=seed,
        status="UNRESOLVED",
        source_instance_sha256=content_hash(source),
    )
    record.provenance = {
        "source_instance_sha256": content_hash(source),
        "original_horizon": source.axis.horizon_slots,
        "changed_fields": [
            "tasks",
            "devices.capacity",
            "axis.horizon_slots",
            "blocked",
            "persons",
            "setups",
        ],
    }
    if gradient == "R0":
        instance, reference, alternate = reconstruct_r0(scale, seed)
        record.regions = _regions_r0(source, reference)
        return _finish(record, instance, reference, alternate)
    order = topological_order(source)
    k = math.ceil(2 * len(order) / 3)
    lag = max([e.lag_min for e in source.precedences] or [0])
    offset = max(
        1,
        sum(
            3
            + setup_slots(
                source, source.devices[0].id, next(t.type for t in source.tasks if t.id == tid)
            )
            for tid in order[:k]
        )
        + k * lag,
    )
    if gradient in ("R2", "R3"):
        windows, closed = source_calendar(source, seed, H_MAX_SLOTS)
    else:
        windows, closed = [], ()
    by_device = {
        d.id: sorted((w.start, w.end) for w in windows if w.device_id == d.id)
        for d in source.devices
    }
    record.provenance.update(
        {
            "calendar_stream": "calendars",
            "closed_devices": list(closed),
            "periodic_extension": "replayed_periodic_closed",
        }
    )
    for _ in range(config.offset_attempts):
        attempt: dict[str, Any] = {"offset": offset}
        try:
            ref, alt, regions = place_pair(
                source, order, offset, by_device, gradient == "R3", H_MAX_SLOTS
            )
            tasks = _task_updates(source, order, ref, gradient)
            horizon = max(t.deadline for t in tasks if t.deadline is not None) + 1
            if horizon > H_MAX_SLOTS:
                raise ValueError("HORIZON_EXCEEDED")
            deadlines = {t.id: t.deadline for t in tasks}
            late = next(
                (
                    tid
                    for tid, a in alt.assignments.items()
                    if deadlines[tid] is not None and a.end > deadlines[tid]
                ),
                None,
            )
            if late:
                attempt.update(
                    {
                        "reason": "ALTERNATE_DEADLINE",
                        "task_id": late,
                        "reference_sha256": content_hash(ref),
                        "alternate_sha256": content_hash(alt),
                    }
                )
                record.attempts.append(attempt)
                offset *= 2
                continue
            original_windows, _ = (
                source_calendar(source, seed, horizon) if gradient in ("R2", "R3") else ([], ())
            )
            instance = source.model_copy(
                update={
                    "axis": source.axis.model_copy(update={"horizon_slots": horizon}),
                    "now": 0,
                    "tasks": tasks,
                    "devices": [d.model_copy(update={"capacity": 1}) for d in source.devices],
                    "blocked": original_windows,
                    "setups": source.setups,
                    "persons": source.persons if gradient == "R3" else [],
                }
            )
            blocked = calibrated_calendar(
                instance, ref, alt, target_capacity(processing_work(instance))
            )
            instance = instance.model_copy(update={"blocked": blocked})
            record.regions = regions
            record.provenance["expanded_horizon"] = horizon
            record.provenance["original_window_count"] = len(original_windows)
            record.provenance["overlay_window_count"] = len(blocked) - len(original_windows)
            attempt.update(
                {
                    "reason": "PLACED",
                    "reference_sha256": content_hash(ref),
                    "alternate_sha256": content_hash(alt),
                }
            )
            record.attempts.append(attempt)
            return _finish(record, instance, ref, alt)
        except (ValueError, CapacityTargetError) as exc:
            attempt["reason"] = str(exc)
            record.attempts.append(attempt)
            record.reason = str(exc)
            return record
    record.reason = "OFFSET_ATTEMPTS_EXHAUSTED"
    return record


def _finish(record: S0CaseRecord, instance: Instance, ref: Plan, alt: Plan) -> S0CaseRecord:
    record.instance = instance
    record.instance_sha256 = content_hash(instance)
    record.reference, record.alternate = ref, alt
    record.metrics = _metrics(instance, ref)
    record.validation = _reports(instance, ref, alt)
    if all(report["passed"] for report in record.validation.values()):
        record.status = "ACCEPTED"
    else:
        record.reason = "REFERENCE_VALIDATION_FAILED"
    return record
