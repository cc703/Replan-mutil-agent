import json

import pytest
from experiments.config import OnlineConfig
from experiments.online import OnlineSession


def config() -> OnlineConfig:
    return OnlineConfig(
        authorized=True,
        max_cost=1.0,
        max_calls=3,
        max_tokens=20,
        input_price_per_million=1.0,
        output_price_per_million=2.0,
        pricing_source="test pricing 2026-11-28",
        input_token_upper_bound=10000,
        input_token_bound_source="stub bound 2026-11-28",
    )


def test_stub_budget_and_unknown_usage_stops(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEEPSEEK_API_KEY", "secret-test")
    requests: list[str] = []

    def transport(url: str, headers: dict[str, str], body: bytes | None, timeout: float) -> bytes:
        requests.append(url)
        assert timeout > 0
        if url.endswith("/models"):
            return json.dumps(
                {"data": [{"id": "deepseek-flash"}, {"id": "deepseek-reasoner"}]}
            ).encode()
        return json.dumps({"choices": [{"message": {"content": "{}"}}]}).encode()

    session = OnlineSession(config(), transport=transport)
    assert session.request({}, 5, False) == "{}"
    assert session.stopped and session.calls[0]["status"] == "unknown"
    with pytest.raises(ValueError):
        session.request({}, 5, False)
    assert len(requests) == 2
    assert "secret-test" not in json.dumps(session.cost_summary())


def test_no_authorization_means_no_transport(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)

    def transport(*args: object) -> bytes:
        raise AssertionError("network must not be used")

    session = OnlineSession(config(), transport=transport)
    with pytest.raises(ValueError):
        session.request({}, 1, False)
    assert not session.calls


def test_cost_limit_rejects_before_transport(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEEPSEEK_API_KEY", "secret-test")
    cfg = config().model_copy(update={"max_cost": 0.0})

    def transport(*args: object) -> bytes:
        raise AssertionError("network must not be used")

    session = OnlineSession(cfg, transport=transport)
    with pytest.raises(ValueError):
        session.request({}, 1, False)
    assert not session.calls


def test_e1_and_e2_stub_cases_and_preflight_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    from datetime import datetime, timezone
    from experiments.config import ExperimentConfig
    from experiments.contracts import Case
    from experiments.online import run_online
    from scheduler_core.axis import TimeAxis
    from scheduler_core.models import Instance, Plan, ReplanParams

    monkeypatch.setenv("DEEPSEEK_API_KEY", "stub-secret")
    instance = Instance(
        axis=TimeAxis(t0=datetime(2026, 1, 1, tzinfo=timezone.utc), horizon_slots=10),
        devices=[],
        tasks=[],
    )
    cfg = ExperimentConfig(
        name="stub",
        mode="smoke",
        experiments=["e1", "e2"],
        scales=["s"],
        utilizations=[0.6],
        deadline_tightness=[1.0],
        severities=["light"],
        seeds=[1],
        repeats=1,
        methods={"e1": ["b1a", "b1c"], "e2": ["b1a"]},
        online_enabled=True,
        online=config(),
    )
    seen: list[object] = []

    def transport(url: str, headers: dict[str, str], body: bytes | None, timeout: float) -> bytes:
        if url.endswith("/models"):
            return json.dumps({"data": [{"id": "deepseek-flash"}]}).encode()
        assert body is not None
        payload = json.loads(body)
        base_data = json.loads(payload["messages"][1]["content"])["base"]
        seen.append(base_data)
        candidate = Plan(
            id="candidate", parent_id=base_data["id"] if base_data else None, assignments={}
        )
        return json.dumps(
            {
                "choices": [{"message": {"content": candidate.model_dump_json()}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            }
        ).encode()

    session = OnlineSession(cfg.online, transport=transport)
    for experiment, base, method in (
        ("e1", None, "b1a"),
        ("e1", None, "b1c"),
        ("e2", Plan(id="base", assignments={}), "b1a"),
    ):
        case = Case(
            case_id=experiment,
            experiment=experiment,
            scale="s",
            seed=1,
            repeat=0,
            factor="",
            factor_value="",
            severity="light",
            slot_minutes=5,
            instance=instance,
            base=base,
            events=[],
            context=None,
            params=ReplanParams(),
        )
        assert run_online(case, method, cfg, session=session).status == "ok"
    assert seen[0] is None and seen[1] is None
    assert isinstance(seen[2], dict) and seen[2]["id"] == "base"
    failed = run_online(case, "b1b", cfg, session=session)
    assert failed.status == "error" and "budget" in str(failed.reason)
    assert len(session.calls) == 3


def test_missing_bound_refuses_before_transport(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEEPSEEK_API_KEY", "stub-secret")
    session = OnlineSession(
        config().model_copy(update={"input_token_upper_bound": None}),
        transport=lambda *a: pytest.fail("transport called"),
    )
    with pytest.raises(ValueError, match="bound"):
        session.request({}, 1, False)
