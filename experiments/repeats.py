"""Freeze case identity and expand independent execution attempts."""

from collections.abc import Iterator

from simulator.log import content_hash

from .contracts import Case


def frozen_hash(case: Case) -> str:
    """Hash the complete fixed template, excluding the execution seed."""
    params = case.params.model_dump(mode="json", exclude={"seed"})
    base = (
        case.base.model_dump(mode="json", exclude={"metrics": {"solve_seconds"}})
        if case.base
        else None
    )
    return content_hash(
        {
            "instance": case.instance,
            "base": base,
            "events": case.events,
            "context": case.context,
            "params": params,
            "failure": case.failure,
            "slot_minutes": case.slot_minutes,
        }
    )


def expand_repeats(case: Case, repeats: int) -> Iterator[Case]:
    """Deep-copy a frozen input for each registered solver seed."""
    identity = frozen_hash(case)
    for repeat in range(repeats):
        seed = (case.seed + repeat) % (2**31)
        item = case.model_copy(deep=True)
        item.repeat = repeat
        item.params = item.params.model_copy(update={"seed": seed})
        item.metadata.update({"frozen_input_sha256": identity, "run_solver_seed": seed})
        yield item
