"""Controlled-overlay construction helpers for registered matrix cells."""

from dataclasses import dataclass
from fractions import Fraction
from typing import Any

from experiments.calibration.matrix_registry import cell_id
from experiments.calibration.s0_construct import build_s0_case
from experiments.calibration.s0_schema import S0CaseRecord
from experiments.calibration.s1_bounds import calculate_bounds
from experiments.calibration.s1_cells import build_cell
from experiments.calibration.s1_records import S1Cell
from experiments.calibration.s2_cells import transform
from scheduler_core.validate import validate
from simulator.log import content_hash


@dataclass(frozen=True)
class ConstructionSettings:
    """Fixed, independently registered attributes consumed by old pure builders."""

    scales: tuple[str, ...] = ("S", "M", "L")
    seeds: range = range(30)
    gradients: tuple[str, ...] = ("R3",)
    offset_attempts: int = 16
    tolerance_points: int = 1
    capacity_attempts: int = 6


def make_donor(scale: str, seed: int) -> S0CaseRecord:
    """Generate using the old S0 R3 rule, with this matrix's validated scope."""
    cell_id(scale, seed, 60, 25)
    return build_s0_case(scale, seed, "R3", ConstructionSettings())  # type: ignore[arg-type]


def base_cell(donor: S0CaseRecord, load: int) -> S1Cell | None:
    """Construct the 0.25 donor or return a retained upstream failure."""
    if (
        donor.status != "ACCEPTED"
        or donor.instance is None
        or donor.reference is None
        or donor.alternate is None
    ):
        return None
    if load in (80, 95):
        return build_cell(donor, load, ConstructionSettings())  # type: ignore[arg-type]
    return S1Cell(
        case_id=cell_id(donor.scale, donor.seed, load, 25),
        source_case_id=donor.case_id,
        scale=donor.scale,
        seed=donor.seed,
        target=60,
        status="CONSTRUCTED",
        bounds=calculate_bounds(donor.instance, 60, 1),
        instance=donor.instance,
        reference=donor.reference,
        alternate=donor.alternate,
        regions=donor.regions,
    )


def derive(cell: S1Cell, tightness: int) -> dict[str, Any]:
    """Transform only deadlines, preserving unavailable and proven donor states."""
    cid = cell_id(cell.scale, cell.seed, cell.target, tightness)
    if cell.status != "CONSTRUCTED":
        return {
            "case_id": cid,
            "status": cell.status,
            "source_cell": cell.model_dump(mode="json"),
            "reason": "SOURCE_INITIAL_CAPACITY_PROOF"
            if cell.status == "INIT_PROVEN_INFEASIBLE"
            else "SOURCE_NOT_CONSTRUCTED",
        }
    if cell.instance is None or cell.reference is None or cell.alternate is None:
        raise ValueError("constructed donor missing evidence")
    source, reference = cell.instance, cell.reference
    for task in source.tasks:
        span = reference.assignments[task.id].end - task.release
        if (
            span < 0
            or task.deadline != task.release + (13 * span + 3) // 4
            or task.deadline >= source.axis.horizon_slots
        ):
            raise ValueError("donor deadline premise failed")
    changes: list[dict[str, Any]]
    if tightness == 25:
        instance, changes = source, []
    else:
        instance, changes = transform(source, reference, Fraction(tightness, 100))
    derived = S1Cell(
        case_id=cid,
        source_case_id=cell.case_id,
        scale=cell.scale,
        seed=cell.seed,
        target=cell.target,
        status="CONSTRUCTED",
        bounds=calculate_bounds(instance, cell.target, 1),
        instance=instance,
        reference=reference,
        alternate=cell.alternate,
        regions=cell.regions,
    )
    return {
        "case_id": cid,
        "status": "CONSTRUCTED",
        "source_cell": cell.model_dump(mode="json"),
        "cell": derived.model_dump(mode="json"),
        "instance_sha256": content_hash(instance),
        "deadline_records": changes,
        "reference_validation": validate(instance, reference).model_dump(mode="json"),
        "alternate_validation": validate(instance, cell.alternate).model_dump(mode="json"),
    }
