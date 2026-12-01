"""Pure S1 construction from an accepted S0 donor."""

from experiments.calibration.s0_calendar import calibrated_calendar
from experiments.calibration.occupancy import setup_slots
from experiments.calibration.s0_schema import S0CaseRecord
from experiments.calibration.s1_bounds import calculate_bounds
from experiments.calibration.s1_capacity import capacities
from experiments.calibration.s1_config import S1Config, cell_id
from experiments.calibration.s1_records import S1Cell
from scheduler_core.validate import validate


def build_cell(donor: S0CaseRecord, target: int, config: S1Config) -> S1Cell:
    """Construct witnesses without IO or solver; unresolved is not a proof."""
    source, ref, donor_alt = donor.instance, donor.reference, donor.alternate
    if source is None or ref is None or donor_alt is None or donor.status != "ACCEPTED":
        raise ValueError("accepted donor and witnesses required")
    bounds = calculate_bounds(source, target, config.tolerance_points)
    cell = S1Cell(
        case_id=cell_id(donor.scale, donor.seed, target),
        source_case_id=donor.case_id,
        scale=donor.scale,
        seed=donor.seed,
        target=target,
        status="INIT_NOT_CONSTRUCTED",
        bounds=bounds,
    )
    if bounds["initial_infeasible"]:
        cell.status = "INIT_PROVEN_INFEASIBLE"
        return cell
    hotspot = source.devices[0].id
    tasks = {t.id: t for t in source.tasks}
    hot = sorted(
        (a for a in ref.assignments.values() if a.device_id == hotspot),
        key=lambda a: (a.start, a.task_id),
    )
    h = bounds["class_bounds"]["heavy"]["min_hits"]
    weights = sorted(
        (
            tasks[a.task_id].duration + setup_slots(source, hotspot, tasks[a.task_id].type)
            for a in hot
        ),
        reverse=True,
    )
    reserve = sum(weights[:h])
    for capacity in capacities(
        bounds["work"],
        target,
        bounds["c_lo"],
        bounds["c_hi"],
        bounds["occupancy"],
        config.capacity_attempts,
        reserve,
    ):
        budget = capacity - bounds["occupancy"]
        selected = []
        for a in reversed(hot):
            weight = tasks[a.task_id].duration + setup_slots(source, hotspot, tasks[a.task_id].type)
            if weight > budget:
                break
            selected.append(a.task_id)
            budget -= weight
        assignments = dict(ref.assignments)
        assignments.update({tid: donor_alt.assignments[tid] for tid in selected})
        alternate = donor_alt.model_copy(update={"assignments": assignments})
        try:
            blocked = calibrated_calendar(source, ref, alternate, capacity)
            instance = source.model_copy(update={"blocked": blocked})
            if not all(validate(instance, plan).passed for plan in (ref, alternate)):
                raise ValueError("WITNESS_VALIDATION_FAILED")
        except ValueError as exc:
            cell.attempts.append({"capacity": capacity, "reason": str(exc)})
            continue
        cell.attempts.append(
            {
                "capacity": capacity,
                "reason": "CONSTRUCTED",
                "priority": "heavy_reserve"
                if capacity - bounds["occupancy"] >= reserve
                else "fallback",
            }
        )
        cell.status, cell.selected_capacity = "CONSTRUCTED", capacity
        cell.instance, cell.reference, cell.alternate = instance, ref, alternate
        cell.reserved_hot_tasks = list(reversed(selected))
        cell.regions = donor.regions
        return cell
    return cell
