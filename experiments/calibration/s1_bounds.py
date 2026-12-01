"""Exact necessary capacity bounds for the controlled cohort."""

from fractions import Fraction
from typing import Any
from experiments.calibration.occupancy import processing_work, setup_slots
from scheduler_core.models import Instance


def capacity_interval(work: int, target: int, tolerance: int) -> tuple[int, int]:
    """Return inclusive integer capacities at the requested utilization tolerance."""
    low = Fraction(work * 100, target + tolerance)
    high = Fraction(work * 100, target - tolerance)
    return (-(-low.numerator // low.denominator), high.numerator // high.denominator)


def calculate_bounds(instance: Instance, target: int, tolerance: int) -> dict[str, Any]:
    """Prove necessary conditions only after checking controlled-family assumptions."""
    devices = {d.id for d in instance.devices}
    if instance.now != 0 or not devices or any(d.capacity != 1 for d in instance.devices):
        raise ValueError("unsupported capacity assumptions")
    if any(
        t.status != "PENDING"
        or t.demand != 1
        or t.duration < 3
        or len(t.compatible_devices) != 1
        or t.compatible_devices[0] not in devices
        for t in instance.tasks
    ):
        raise ValueError("unsupported task assumptions")
    work = processing_work(instance)
    occupancy = sum(
        t.duration + setup_slots(instance, t.compatible_devices[0], t.type) for t in instance.tasks
    )
    lo, hi = capacity_interval(work, target, tolerance)
    n = len(instance.tasks)
    hits = {"light": 1, "medium": max(1, (n + 9) // 10), "heavy": 3 * n // 10 + 1}
    classes = {}
    for level, h in hits.items():
        rows = []
        for device in instance.devices:
            durations = sorted(
                t.duration for t in instance.tasks if t.compatible_devices[0] == device.id
            )
            loss = (1 if h == 1 else 2 + sum(durations[: h - 2])) if len(durations) >= h else None
            rows.append(
                {
                    "device_id": device.id,
                    "compatible_count": len(durations),
                    "min_loss": loss,
                    "excluded": len(durations) < h or (loss is not None and hi - occupancy < loss),
                    "durations": durations,
                }
            )
        classes[level] = {
            "min_hits": h,
            "proved": all(row["excluded"] for row in rows),
            "devices": rows,
        }
    return {
        "work": work,
        "occupancy": occupancy,
        "c_lo": lo,
        "c_hi": hi,
        "initial_infeasible": occupancy > hi,
        "class_bounds": classes,
        "assumptions": "unit capacity and demand; pending at zero; unique known device; fixed setup; processing duration >= 3",
        "waiting": n,
        "capacity_slack": hi - occupancy,
    }
