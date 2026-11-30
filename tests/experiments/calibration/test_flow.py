from experiments.calibration.flow import resource_certificates
from tests.experiments.calibration.test_occupancy import sample


def test_resource_bounds() -> None:
    inst = sample()
    assert resource_certificates(inst) == []
    inst.tasks[0].duration = 5
    certs = resource_certificates(inst)
    assert any(
        c.resource_kind == "device" and c.required == 14 and c.available == 10 for c in certs
    )
    inst.tasks[0].requires_person = True
    assert any(c.resource_kind == "person" and not c.resources for c in resource_certificates(inst))


def test_certificates_against_enumerated_schedules() -> None:
    from itertools import product

    from scheduler_core.models import Device, Task

    inst = sample()
    inst.axis.horizon_slots = 4
    inst.blocked = []
    inst.setups = []
    inst.devices = [Device(id="a", type="x"), Device(id="b", type="x")]
    for duration, allowed_a, allowed_b in product(
        (1, 2, 3), (("a",), ("a", "b")), (("a",), ("a", "b"))
    ):
        inst.tasks = [
            Task(
                id="a",
                experiment_id="e",
                type="x",
                duration=duration,
                compatible_devices=list(allowed_a),
            ),
            Task(
                id="b",
                experiment_id="e",
                type="x",
                duration=duration,
                compatible_devices=list(allowed_b),
            ),
        ]
        feasible = any(
            da != db or sa + duration <= sb or sb + duration <= sa
            for da, db, sa, sb in product(
                allowed_a, allowed_b, range(5 - duration), range(5 - duration)
            )
        )
        if feasible:
            assert not resource_certificates(inst)


def test_large_proper_subset_violation() -> None:
    from scheduler_core.models import Device, Task

    inst = sample()
    inst.axis.horizon_slots = 2
    inst.blocked = []
    inst.setups = []
    inst.devices = [Device(id=f"d{i:02}", type="x") for i in range(20)]
    inst.tasks = [
        Task(id=f"t{i}", experiment_id="e", type="x", duration=2, compatible_devices=["d00", "d01"])
        for i in range(3)
    ]
    certs = resource_certificates(inst)
    assert len(certs) == 1
    assert certs[0].resources == ("d00", "d01")
    assert (certs[0].required, certs[0].available) == (6, 4)


def test_flow_matches_exhaustive_subset_oracle() -> None:
    from itertools import product

    from experiments.calibration.flow import _certificate

    resources = ("a", "b", "c")
    choices = [set(r for i, r in enumerate(resources) if mask & (1 << i)) for mask in range(8)]
    capacities = {r: 2 for r in resources}
    subsets = choices
    for first, second, third in product(choices, repeat=3):
        tasks = [("x", first, 2), ("y", second, 2), ("z", third, 2)]
        oracle = any(
            sum(work for _, allowed, work in tasks if allowed <= subset)
            > sum(capacities[r] for r in subset)
            for subset in subsets
        )
        cert = _certificate("device", capacities, tasks)
        assert (cert is not None) == oracle
        if cert:
            assert cert.required > cert.available
