"""Build initial, single-event, rolling, ablation and sensitivity cases."""

from collections.abc import Iterator
from itertools import product
from typing import Any, NamedTuple

from scheduler_core.generate import generate_instance
from scheduler_core.models import DeviceOutage, Instance, Plan, ReplanParams
from scheduler_core.replanning.events import prepare_raw
from scheduler_core.solve_initial import solve_initial_detailed
from scheduler_core.validation_context import ExecutionSnapshot, ValidationContext
from simulator.log import content_hash

from .config import ExperimentConfig
from .contracts import Case
from .events import direct_affected, rolling_outages, select_outage
from .feasible_contracts import EventBundle
from .slots import convert_baseline_plan, convert_event, convert_slots, rescale_window
from .baseline_store import load_baseline
from scheduler_core.validate import validate


class _Variant(NamedTuple):
    factor: str
    value: int | float


def variants(config: ExperimentConfig) -> Iterator[_Variant]:
    """Enumerate the four one-factor sensitivity axes in configuration order."""
    for factor, values in config.e5.model_dump().items():
        for value in values:
            yield _Variant(factor, value)


def _initial_plan(instance: Instance, params: ReplanParams) -> Plan | None:
    return solve_initial_detailed(
        instance,
        time_limit_s=params.total_budget_s,
        num_workers=params.num_workers,
        seed=params.seed,
    ).plan


def _post(case: Case, event: DeviceOutage) -> Case:
    assert case.base is not None
    snapshot = ExecutionSnapshot(
        plan_id=case.base.id, as_of=case.instance.now, base_as_of=case.instance.now
    )
    instance, context = prepare_raw(
        case.instance, case.base, [event], ValidationContext(snapshot=snapshot)
    )
    return case.model_copy(update={"instance": instance, "events": [event], "context": context})


def _sensitivity(base_case: Case, event: DeviceOutage, config: ExperimentConfig) -> Iterator[Case]:
    physical: dict[str, Any] = {"instance": base_case.instance, "event": event}
    if config.baseline.strategy == "constructive_v1":
        physical["assignments"] = base_case.base.assignments if base_case.base else None
    physical_hash = content_hash(physical)
    source_minutes = base_case.instance.axis.slot_minutes
    source_horizon = base_case.instance.axis.horizon_slots * source_minutes
    for factor, value in variants(config):
        case = base_case.model_copy(update={"factor": factor, "factor_value": str(value)})
        params = case.params
        selected_event = event
        metadata = {
            **case.metadata,
            "physical_sha256": physical_hash,
            "source_horizon_minutes": source_horizon,
            "effective_horizon_minutes": source_horizon,
        }
        try:
            if factor == "beta_alpha":
                params = params.model_copy(
                    update={
                        "beta_moved": params.beta_moved * value,
                        "beta_switched": params.beta_switched * value,
                        "beta_shift": params.beta_shift * value,
                    }
                )
            elif factor != "slot_minutes":
                params = params.model_copy(update={factor: value})
            elif (target := int(value)) != source_minutes:
                metadata["effective_horizon_minutes"] = (source_horizon // target) * target
                instance = convert_slots(case.instance, target)
                if (
                    config.baseline.strategy == "constructive_v1"
                    and convert_slots(instance, source_minutes) != case.instance
                ):
                    raise ValueError("instance not exactly representable")
                converted = convert_event(
                    event, source_minutes, target, target_horizon=instance.axis.horizon_slots
                )
                assert isinstance(converted, DeviceOutage)
                if (
                    config.baseline.strategy == "constructive_v1"
                    and convert_event(converted, target, source_minutes) != event
                ):
                    raise ValueError("event not exactly representable")
                selected_event = converted
                params = params.model_copy(
                    update={
                        "window_slots": rescale_window(params.window_slots, source_minutes, target)
                    }
                )
                case = case.model_copy(
                    update={
                        "instance": instance,
                        "slot_minutes": target,
                        "base": (
                            convert_baseline_plan(case.base, source_minutes, target)
                            if config.baseline.strategy == "constructive_v1"
                            and case.base is not None
                            else _initial_plan(instance, base_case.params)
                        ),
                    }
                )
            case = case.model_copy(update={"params": params, "metadata": metadata})
            if (
                config.baseline.strategy == "constructive_v1"
                and case.base is not None
                and not validate(case.instance, case.base).passed
            ):
                yield case.model_copy(update={"failure": "retimed_baseline_invalid"})
                continue
            if case.base is None:
                yield case.model_copy(update={"failure": "retimed_initial_plan_unavailable"})
            else:
                yield _post(case, selected_event)
        except ValueError:
            yield case.model_copy(
                update={"failure": "case_not_representable_on_grid", "metadata": metadata}
            )


def _failed_group(case: Case, config: ExperimentConfig, reason: str) -> Iterator[Case]:
    if case.experiment != "e5":
        yield case.model_copy(update={"failure": reason})
        return
    for factor, value in variants(config):
        yield case.model_copy(
            update={"factor": factor, "factor_value": str(value), "failure": reason}
        )


def _bounded_weights(instance: Instance, decimals: int) -> Instance:
    """Represent generated weights at the experiment's common decimal precision."""
    quantum = 10**-decimals
    tasks = [
        task.model_copy(update={"weight": max(quantum, round(task.weight, decimals))})
        if task.weight > 0
        else task
        for task in instance.tasks
    ]
    return instance.model_copy(update={"tasks": tasks})


def _build_templates(config: ExperimentConfig) -> Iterator[Case]:
    """Generate one physical instance per design cell and reuse it for all methods."""
    for scale, util, tightness, seed in product(
        config.scales,
        config.utilizations,
        config.deadline_tightness,
        config.seeds,
    ):
        original = generate_instance(scale.upper(), util, tightness, seed)
        instance = _bounded_weights(original, config.objective_weight_decimals)
        params = config.solver.model_copy(update={"seed": seed % (2**31)})
        common = Case(
            case_id=f"{scale}-{util}-{tightness}-{seed}",
            experiment="e1",
            scale=scale,
            seed=seed,
            repeat=0,
            factor="method",
            factor_value="default",
            severity="none",
            slot_minutes=instance.axis.slot_minutes,
            instance=instance,
            base=None,
            events=[],
            context=None,
            params=params,
            metadata={
                "utilization": util,
                "deadline_tightness": tightness,
                "generator_instance_sha256": content_hash(original),
                "objective_weight_decimals": config.objective_weight_decimals,
            },
        )
        if "e1" in config.experiments:
            yield common
        followup = [item for item in config.experiments if item != "e1"]
        if not followup:
            continue
        bundles: dict[str, EventBundle] = {}
        if config.baseline.strategy == "constructive_v1":
            if not config.baseline.catalog_path:
                raise ValueError("constructive baseline requires a catalog path")
            result, bundles = load_baseline(
                config.baseline.catalog_path,
                scale,
                util,
                tightness,
                seed,
                config.baseline,
                config.objective_weight_decimals,
                config.event_search_limit,
            )
            base = result.base
            if result.instance is not None:
                instance = result.instance
            common = common.model_copy(
                update={
                    "instance": instance,
                    "slot_minutes": instance.axis.slot_minutes,
                    "metadata": {
                        **common.metadata,
                        "baseline_catalog": str(config.baseline.catalog_path),
                        "baseline_metadata": result.metadata,
                    },
                }
            )
        else:
            result = None
            base = _initial_plan(instance, params)
        events_by_severity: dict[str, DeviceOutage | None] = {}
        for experiment, severity in product(followup, config.severities):
            case = common.model_copy(
                update={
                    "experiment": experiment,
                    "case_id": f"{common.case_id}-{severity}",
                    "severity": severity,
                    "base": base,
                }
            )
            if bundles:
                case = case.model_copy(
                    update={
                        "metadata": {
                            **case.metadata,
                            "event_bundle": bundles[severity].metadata,
                            "physical_instance_sha256": content_hash(instance),
                            "physical_base_sha256": content_hash(base.assignments)
                            if base
                            else None,
                            "physical_event_sha256": content_hash(bundles[severity].anchor)
                            if bundles[severity].anchor
                            else None,
                        }
                    }
                )
            if base is None:
                yield from _failed_group(
                    case,
                    config,
                    result.failure if result and result.failure else "initial_plan_unavailable",
                )
            elif experiment == "e3":
                sequence = (
                    bundles[severity].sequence
                    if bundles
                    else rolling_outages(instance, base, severity)
                )
                yield case.model_copy(
                    update={
                        "events": sequence,
                        "failure": None if sequence else "sequence_unavailable",
                    }
                )
            else:
                if severity not in events_by_severity:
                    events_by_severity[severity] = (
                        bundles[severity].anchor
                        if bundles
                        else select_outage(instance, base, severity, config.event_search_limit)
                    )
                event = events_by_severity[severity]
                if event is None:
                    yield from _failed_group(case, config, "no_single_event_in_severity_band")
                    continue
                affected, waiting = direct_affected(base, instance, event)
                case = case.model_copy(
                    update={
                        "metadata": {
                            **case.metadata,
                            "direct_affected": affected,
                            "waiting": waiting,
                        }
                    }
                )
                if experiment == "e5":
                    yield from _sensitivity(case, event, config)
                else:
                    yield _post(case, event)


def build_cases(config: ExperimentConfig) -> Iterator[Case]:
    """Freeze each input before expanding independent execution attempts."""
    from .repeats import expand_repeats

    for template in _build_templates(config):
        yield from expand_repeats(template, config.repeats)
