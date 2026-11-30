"""Earliest completion relaxation for pending task DAGs."""

from dataclasses import dataclass

from scheduler_core.models import Instance
from .occupancy import open_intervals, setup_slots


@dataclass(frozen=True)
class PropagationResult:
    earliest_completion: dict[str, int]
    impossible_task: str | None
    reason: str | None


def earliest_completion(instance: Instance) -> PropagationResult:
    """Relax resource competition and compute earliest completion or a proof."""
    if instance.now != 0 or any(t.status != "PENDING" for t in instance.tasks):
        raise ValueError("only all-PENDING instances at now=0 are supported")
    tasks = {t.id: t for t in instance.tasks}
    pending = set(tasks)
    ends: dict[str, int] = {}
    devices = {d.id: d for d in instance.devices}
    while pending:
        ready = sorted(
            tid
            for tid in pending
            if all(p.pred in ends for p in instance.precedences if p.succ == tid)
        )
        if not ready:
            return PropagationResult(ends, None, "cycle: unknown")
        for tid in ready:
            task = tasks[tid]
            release = max(
                [task.release]
                + [ends[p.pred] + p.lag_min for p in instance.precedences if p.succ == tid]
            )
            choices = []
            for did in sorted(set(task.compatible_devices)):
                if did not in devices or devices[did].capacity < task.demand:
                    continue
                setup = setup_slots(instance, did, task.type)
                windows = [(w.start, w.end) for w in instance.blocked if w.device_id == did]
                for start, end in open_intervals(instance.axis.horizon_slots, windows):
                    processing_start = max(release, start + setup)
                    if processing_start + task.duration <= end:
                        choices.append(processing_start + task.duration)
                        break
            if not choices:
                return PropagationResult(ends, tid, "no compatible continuous device interval")
            ends[tid] = min(choices)
            if task.deadline is not None and ends[tid] > task.deadline:
                return PropagationResult(ends, tid, "deadline")
            pending.remove(tid)
    return PropagationResult(ends, None, None)
