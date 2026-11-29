"""LLM baseline with an injected, transport-independent generation callback."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
import time

from pydantic import ValidationError
from scheduler_core.models import Event, Instance, Plan
from scheduler_core.validate import validate
from scheduler_core.validation_context import ValidationContext


@dataclass
class B1Result:
    """Last parsed candidate and sanitized per-round validation outcomes."""

    plan: Plan | None = None
    valid: bool = False
    reason: str = "no_plan"
    rounds: list[dict[str, object]] = field(default_factory=list)


def b1_detailed(
    inst: Instance,
    plan0: Plan | None,
    events: Sequence[Event],
    llm: Callable[[dict[str, object], float], str],
    *,
    feedback_rounds: int = 0,
    context: ValidationContext | None = None,
    budget_s: float = 10.0,
) -> B1Result:
    """Generate at most one plus feedback rounds, sharing one wall-clock budget."""
    if not 0 <= feedback_rounds <= 2 or budget_s <= 0:
        raise ValueError("invalid feedback rounds or budget")
    started = time.monotonic()
    outcome = B1Result()
    feedback: list[dict[str, object]] = []
    for _ in range(feedback_rounds + 1):
        remaining = budget_s - (time.monotonic() - started)
        if remaining <= 0:
            outcome.reason = "timeout"
            break
        request: dict[str, object] = {
            "instance": inst.model_dump(mode="json"),
            "base": plan0.model_dump(mode="json") if plan0 is not None else None,
            "events": [event.model_dump(mode="json") for event in events],
            "feedback": feedback,
        }
        remaining = budget_s - (time.monotonic() - started)
        if remaining <= 0:
            outcome.reason = "timeout"
            break
        try:
            response = llm(request, remaining)
            if time.monotonic() - started > budget_s:
                outcome.reason = "timeout"
                break
        except TimeoutError:
            outcome.reason = "timeout"
            break
        try:
            candidate = Plan.model_validate_json(response)
        except (ValueError, ValidationError):
            outcome.reason = "parse_error"
            feedback = [{"code": "parse_error"}]
            outcome.rounds.append({"status": "parse_error"})
            continue
        outcome.plan = candidate
        report = validate(inst, candidate, base=plan0, context=context)
        feedback = [v.model_dump(mode="json") for v in report.violations]
        outcome.rounds.append(
            {
                "status": "valid" if report.passed else "invalid",
                "violation_codes": [v.code for v in report.violations],
            }
        )
        outcome.valid = report.passed
        outcome.reason = "ok" if report.passed else "invalid"
        if report.passed:
            break
    return outcome


def b1_llm_replan(
    inst: Instance,
    plan0: Plan,
    events: Sequence[Event],
    llm: Callable[[dict[str, object], float], str],
    *,
    feedback_rounds: int = 0,
) -> Plan | None:
    """Return only an independently validated model-generated plan."""
    result = b1_detailed(inst, plan0, events, llm, feedback_rounds=feedback_rounds)
    return result.plan if result.valid else None
