"""Pure task-level deadline transformation for S2."""

from fractions import Fraction
from typing import Any

from scheduler_core.models import Instance, Plan
from scheduler_core.validate import validate
from experiments.calibration.s1_bounds import calculate_bounds
from experiments.calibration.s1_records import S1Cell
from experiments.calibration.s0_schema import S0CaseRecord
from experiments.calibration.s2_config import cell_id
from simulator.log import content_hash


def transform(
    instance: Instance, reference: Plan, tightness: Fraction
) -> tuple[Instance, list[dict[str, Any]]]:
    """Copy an instance, replacing only deadlines using each task's release."""
    if not Fraction(0) <= tightness <= Fraction(1):
        raise ValueError("tightness must lie between zero and one")
    multiplier = 1 + 3 * (1 - tightness)
    tasks, records = [], []
    for task in instance.tasks:
        end = reference.assignments[task.id].end
        span = end - task.release
        if span < 0:
            raise ValueError("reference ends before task release")
        offset = multiplier * span
        deadline = min(
            instance.axis.horizon_slots, task.release + -(-offset.numerator // offset.denominator)
        )
        tasks.append(task.model_copy(update={"deadline": deadline}, deep=True))
        records.append(
            {
                "task_id": task.id,
                "release": task.release,
                "reference_end": end,
                "multiplier": str(multiplier),
                "old_deadline": task.deadline,
                "new_deadline": deadline,
            }
        )
    result = instance.model_copy(update={"tasks": tasks}, deep=True)
    if not validate(result, reference).passed:
        raise ValueError("reference violates transformed instance")
    return result, records


def make_cell(
    donor: S0CaseRecord | S1Cell, load: int, tightness: int, source_sha256: str
) -> dict[str, Any]:
    """Derive and independently validate one cell from its frozen donor."""
    source, reference, alternate = donor.instance, donor.reference, donor.alternate
    if source is None or reference is None or alternate is None:
        raise ValueError("missing donor evidence")
    for task in source.tasks:
        span = reference.assignments[task.id].end - task.release
        if span < 0 or task.deadline != task.release + (13 * span + 3) // 4:
            raise ValueError("donor deadline does not match registered formula")
        if task.deadline >= source.axis.horizon_slots:
            raise ValueError("donor deadline is not strictly below horizon")
    instance, records = transform(source, reference, Fraction(tightness, 100))
    cid = cell_id(load, tightness, donor.scale, donor.seed)
    cell = S1Cell(
        case_id=cid,
        source_case_id=donor.case_id,
        scale=donor.scale,
        seed=donor.seed,
        target=load,
        status="CONSTRUCTED",
        bounds=calculate_bounds(instance, load, 1),
        instance=instance,
        reference=reference,
        alternate=alternate,
        regions=donor.regions,
    )
    return {
        "case_id": cid,
        "load": load,
        "tightness": tightness,
        "source_case_id": donor.case_id,
        "source_sha256": source_sha256,
        "instance_sha256": content_hash(instance),
        "deadline_records": records,
        "reference_validation": validate(instance, reference).model_dump(mode="json"),
        "alternate_validation": validate(instance, alternate).model_dump(mode="json"),
        "cell": cell.model_dump(mode="json"),
    }
