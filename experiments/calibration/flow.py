"""Conservative resource-subset capacity certificates."""

from dataclasses import dataclass
from collections import deque

from scheduler_core.models import Instance
from .occupancy import open_device_capacity, open_intervals, setup_slots


@dataclass(frozen=True)
class Certificate:
    resource_kind: str
    resources: tuple[str, ...]
    tasks: tuple[str, ...]
    required: int
    available: int


def _certificate(
    kind: str, capacities: dict[str, int], tasks: list[tuple[str, set[str], int]]
) -> Certificate | None:
    """Find a violated Hall bound by a deterministic residual-network cut."""
    ordered = sorted(tasks, key=lambda item: item[0])
    resources = sorted(capacities)
    source = 0
    task_base = 1
    resource_base = task_base + len(ordered)
    sink = resource_base + len(resources)
    residual: list[dict[int, int]] = [{} for _ in range(sink + 1)]

    def edge(a: int, b: int, capacity: int) -> None:
        residual[a][b] = capacity
        residual[b][a] = 0

    total = sum(work for _, _, work in ordered)
    for i, (_, choices, work) in enumerate(ordered):
        edge(source, task_base + i, work)
        for j, resource in enumerate(resources):
            if resource in choices:
                edge(task_base + i, resource_base + j, total + 1)
    for j, resource in enumerate(resources):
        edge(resource_base + j, sink, capacities[resource])

    while True:
        parent = {source: -1}
        queue = deque([source])
        while queue and sink not in parent:
            node = queue.popleft()
            for nxt, capacity in sorted(residual[node].items()):
                if capacity > 0 and nxt not in parent:
                    parent[nxt] = node
                    queue.append(nxt)
        if sink not in parent:
            break
        path = []
        node = sink
        while node != source:
            prev = parent[node]
            path.append((prev, node))
            node = prev
        amount = min(residual[a][b] for a, b in path)
        for a, b in path:
            residual[a][b] -= amount
            residual[b][a] += amount

    subset = tuple(resource for j, resource in enumerate(resources) if resource_base + j in parent)
    selected = [(tid, work) for tid, choices, work in ordered if choices <= set(subset)]
    required = sum(work for _, work in selected)
    available = sum(capacities[resource] for resource in subset)
    if required > available:
        return Certificate(kind, subset, tuple(tid for tid, _ in selected), required, available)
    return None


def resource_certificates(instance: Instance) -> list[Certificate]:
    """Find violated subset bounds; unsupported execution states are rejected."""
    if instance.now != 0 or any(t.status != "PENDING" for t in instance.tasks):
        raise ValueError("only all-PENDING instances at now=0 are supported")
    device_caps = open_device_capacity(instance)
    devices = {d.id: d for d in instance.devices}
    person_caps = {
        p.id: sum(
            e - s
            for s, e in open_intervals(
                instance.axis.horizon_slots, [(w.start, w.end) for w in p.blocked]
            )
        )
        for p in instance.persons
    }
    groups: list[tuple[str, dict[str, int], list[tuple[str, set[str], int]]]] = []
    device_tasks = []
    person_tasks = []
    for task in instance.tasks:
        choices = {
            d
            for d in task.compatible_devices
            if d in devices and devices[d].capacity >= task.demand
        }
        minimum = task.duration + min(
            (setup_slots(instance, d, task.type) for d in choices), default=0
        )
        device_tasks.append((task.id, choices, minimum * task.demand))
        if task.needs_person:
            person_tasks.append(
                (
                    task.id,
                    {p.id for p in instance.persons if task.required_skills <= p.skills},
                    task.duration,
                )
            )
    groups.extend([("device", device_caps, device_tasks), ("person", person_caps, person_tasks)])
    results = []
    for kind, capacities, tasks in groups:
        certificate = _certificate(kind, capacities, tasks)
        if certificate is not None:
            results.append(certificate)
    return results
