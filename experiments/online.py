"""Explicit run-scoped online cost ledger and B1 adapter."""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable
from typing import Any

from agent.llm import DeepSeek, _http
from scheduler_core.baselines.b1_llm import b1_detailed
from .config import ExperimentConfig, OnlineConfig
from .contracts import Case, MethodResult, Status


class OnlineSession:
    """Track a single run; never reuse a session for another run."""

    def __init__(
        self, config: OnlineConfig, *, transport: Callable[..., bytes] | None = None
    ) -> None:
        self.config = config
        self.transport = transport
        self.calls: list[dict[str, Any]] = []
        self.total = 0.0
        self.stopped = False

    def cost_summary(self) -> dict[str, Any]:
        return {
            "currency": self.config.currency,
            "total_estimated": self.total,
            "stopped": self.stopped,
            "calls": self.calls,
            "pricing_source": self.config.pricing_source,
            "input_token_upper_bound": self.config.input_token_upper_bound,
            "input_token_bound_source": self.config.input_token_bound_source,
        }

    def check(self) -> None:
        c = self.config
        if not c.authorized or not os.environ.get("DEEPSEEK_API_KEY"):
            raise ValueError("online authorization and credential required")
        if (
            c.input_price_per_million is None
            or c.output_price_per_million is None
            or not c.pricing_source
        ):
            raise ValueError("pricing and source required")
        if c.input_token_upper_bound is None or not c.input_token_bound_source:
            raise ValueError("documented input token bound and source required")
        if self.stopped or len(self.calls) >= c.max_calls:
            raise ValueError("online call budget exhausted")

    def request(self, payload: dict[str, object], timeout: float, thinking: bool) -> str:
        self.check()
        c = self.config
        assert c.input_price_per_million is not None and c.output_price_per_million is not None
        input_bound = c.input_token_upper_bound
        assert input_bound is not None
        reserve = (
            input_bound * c.input_price_per_million + c.max_tokens * c.output_price_per_million
        ) / 1_000_000
        if self.total + reserve > c.max_cost:
            raise ValueError("online cost budget exhausted")
        started = time.monotonic()
        transport = self.transport or _http

        def bounded(url: str, headers: dict[str, str], body: bytes | None, limit: float) -> bytes:
            remaining = timeout - (time.monotonic() - started)
            if remaining <= 0:
                raise TimeoutError()
            return transport(url, headers, body, min(limit, remaining))

        entry: dict[str, Any] = {"status": "unknown", "reserved": reserve}
        self.calls.append(entry)
        try:
            client = DeepSeek(os.environ["DEEPSEEK_API_KEY"], transport=bounded)
            remaining = timeout - (time.monotonic() - started)
            if remaining <= 0:
                raise TimeoutError()
            response, metadata = client.generate_plan(
                payload, timeout=remaining, max_tokens=c.max_tokens, thinking=thinking
            )
            usage = metadata.get("usage")
            if not isinstance(usage, dict):
                self.stopped = True
                return response
            inp, out = usage.get("prompt_tokens"), usage.get("completion_tokens")
            if any(not isinstance(n, int) or isinstance(n, bool) or n < 0 for n in (inp, out)):
                self.stopped = True
                return response
            assert isinstance(inp, int) and isinstance(out, int)
            # Prices are treated as upper bounds for all token categories.
            cost = (inp * c.input_price_per_million + out * c.output_price_per_million) / 1_000_000
            self.total += cost
            entry.update(
                status="estimated",
                cost=cost,
                input_tokens=inp,
                output_tokens=out,
                model=metadata["model"],
            )
            if cost > reserve or self.total > c.max_cost:
                self.stopped = True
            return response
        except Exception:
            self.stopped = True
            raise RuntimeError("online request failed; cost unknown") from None


def run_online(
    case: Case, method: str, config: ExperimentConfig, *, session: OnlineSession | None = None
) -> MethodResult:
    """Run an online baseline with an explicitly shared ledger."""
    start = time.monotonic()
    if not config.online_enabled or session is None or case.scale == "l":
        return MethodResult(status="skipped", plan=None, reason="online unavailable or excluded")
    if method not in ("b1a", "b1b", "b1c"):
        return MethodResult(status="error", plan=None, reason="unsupported online case")
    try:
        result = b1_detailed(
            case.instance,
            case.base,
            case.events,
            lambda payload, remaining: session.request(payload, remaining, method == "b1c"),
            feedback_rounds=2 if method == "b1b" else 0,
            context=case.context,
            budget_s=case.params.total_budget_s,
        )
        status: Status = (
            "ok"
            if result.valid
            else (
                "invalid"
                if result.plan
                else ("timeout" if result.reason == "timeout" else "no_plan")
            )
        )
        return MethodResult(
            status=status,
            plan=result.plan,
            elapsed_s=time.monotonic() - start,
            reason=result.reason,
            extras={"rounds": json.loads(json.dumps(result.rounds))},
        )
    except (ValueError, RuntimeError):
        return MethodResult(
            status="error",
            plan=None,
            elapsed_s=time.monotonic() - start,
            reason="online request unavailable or budget exhausted",
        )
