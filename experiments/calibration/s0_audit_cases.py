"""Independent construction and source evidence checks for S0."""

from pathlib import Path
from typing import Any


def check_cases(run: Path, index: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Check all preregistered identities and literal case files."""
    from experiments.calibration.s0_audit import checked_file
    from experiments.calibration.occupancy import (
        open_device_capacity,
        plan_device_occupancy,
        processing_work,
    )
    from experiments.calibration.s0_config import FAMILY, case_id
    from experiments.calibration.s0_schema import S0CaseRecord
    from scheduler_core.validate import validate
    from simulator.log import content_hash

    if index.get("schema_version") != 1:
        raise ValueError("unexpected cases index version")
    expected = {
        (g, s, n) for g in ("R0", "R1", "R2", "R3") for s in ("S", "M", "L") for n in range(3)
    }
    seen: set[tuple[str, str, int]] = set()
    records: dict[str, dict[str, Any]] = {}
    for link in index["cases"]:
        data = checked_file(run, link["path"], link["sha256"])
        record = S0CaseRecord.model_validate(data)
        key = (record.gradient, record.scale, record.seed)
        if key in seen or record.case_id in records or key not in expected:
            raise ValueError(f"duplicate or unexpected case: {key}")
        if record.family != FAMILY or record.case_id != case_id(
            record.scale, record.seed, record.gradient
        ):
            raise ValueError(f"case identity mismatch: {key}")
        if link["case_id"] != record.case_id or link["status"] != record.status:
            raise ValueError(f"case link mismatch: {key}")
        seen.add(key)
        if record.instance is not None:
            if content_hash(record.instance) != record.instance_sha256:
                raise ValueError(f"instance hash mismatch: {key}")
            if record.status.lower() == "accepted":
                if record.reference is None or record.alternate is None:
                    raise ValueError(f"missing witnesses: {key}")
                for plan in (record.reference, record.alternate):
                    if not validate(record.instance, plan).passed:
                        raise ValueError(f"invalid witness: {key}")
                for task in record.instance.tasks:
                    end = record.reference.assignments[task.id].end
                    deadline = task.release + (13 * (end - task.release) + 3) // 4
                    if task.deadline != deadline or record.instance.axis.horizon_slots <= deadline:
                        raise ValueError(f"deadline mismatch: {key}/{task.id}")
                work = processing_work(record.instance)
                capacity = sum(open_device_capacity(record.instance).values())
                occupancy = plan_device_occupancy(record.instance, record.reference)
                metrics = {
                    "W_proc": work,
                    "W_setup": occupancy - work,
                    "W_occ": occupancy,
                    "C_net": capacity,
                    "processing_ratio": {"numerator": work, "denominator": capacity},
                    "occupancy_ratio": {"numerator": occupancy, "denominator": capacity},
                }
                if record.metrics != metrics:
                    raise ValueError(f"metrics mismatch: {key}")
                reports = {
                    "reference": validate(record.instance, record.reference).model_dump(
                        mode="json"
                    ),
                    "alternate": validate(record.instance, record.alternate).model_dump(
                        mode="json"
                    ),
                }
                if record.validation != reports:
                    raise ValueError(f"validation report mismatch: {key}")
                if capacity <= 0 or not 59 * capacity <= 100 * work <= 61 * capacity:
                    raise ValueError(f"processing target mismatch: {key}")
        records[record.case_id] = data
    if seen != expected:
        raise ValueError(f"missing preregistered cases: {sorted(expected - seen)}")
    return records


def check_source(record_data: dict[str, Any], source_data: dict[str, Any]) -> None:
    """Recreate the generator input and check restored resource fields."""
    from experiments.calibration.s0_schema import S0CaseRecord
    from scheduler_core.generate import generate_instance
    from scheduler_core.models import Instance
    from simulator.log import content_hash

    record = S0CaseRecord.model_validate(record_data)
    source = Instance.model_validate(source_data)
    expected = generate_instance(record.scale, 0.6, 0.25, record.seed)
    if source != expected or content_hash(source) != record.source_instance_sha256:
        raise ValueError(f"source instance mismatch: {record.case_id}")
    instance = record.instance
    if instance is None:
        return
    if record.gradient in {"R1", "R2", "R3"} and instance.setups != source.setups:
        raise ValueError(f"setup mismatch: {record.case_id}")
    if record.gradient == "R3":
        if instance.persons != source.persons:
            raise ValueError(f"person mismatch: {record.case_id}")
        originals = {task.id: task for task in source.tasks}
        for task in instance.tasks:
            original = originals[task.id]
            if (task.requires_person, task.required_skills) != (
                original.requires_person,
                original.required_skills,
            ):
                raise ValueError(f"task skills mismatch: {record.case_id}/{task.id}")
    if record.gradient in {"R2", "R3"}:
        maintained = [window for window in source.blocked if window.kind == "MAINT"]
        if not all(window in instance.blocked for window in maintained):
            raise ValueError(f"maintenance mismatch: {record.case_id}")
