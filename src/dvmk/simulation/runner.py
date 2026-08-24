"""Configuration-driven repeated-market simulation."""

from __future__ import annotations

import json
import math
import random
import time
from collections import defaultdict
from copy import deepcopy
from pathlib import Path
from typing import Any

from dvmk.benchmark.metrics import measure_outcome
from dvmk.benchmark.runner import (
    _deep_merge,
    _path_get,
    _redact_config,
    _scale_values,
    _stable_seed,
    _state_handoff,
    _task_value_view,
)
from dvmk.core.config import load_yaml
from dvmk.core.io import ensure_dir, write_json, write_jsonl
from dvmk.core.run_metadata import add_input_artifact, file_sha256, finish_run, start_run
from dvmk.pricing.base import Bid, PricingResult
from dvmk.pricing.registry import get_mechanism, import_builtin_mechanisms
from dvmk.pricing.runner import (
    SUPPORTED_VALUATION_SCHEMAS,
    _build_value_views,
    _normalize_value_records,
)

from .base import StrategyDecision
from .registry import get_strategy, import_builtin_strategies

SIMULATION_SCHEMA_VERSION = "dvmk.market_simulation/v1"
SIMULATION_ROUND_SCHEMA_VERSION = "dvmk.market_simulation_round/v1"


def _strategy_config(value: Any) -> dict[str, Any]:
    if isinstance(value, str):
        return {"name": value, "params": {}}
    if not isinstance(value, dict):
        raise TypeError("Participant strategy must be a name or mapping")
    if not str(value.get("name", "")).strip():
        raise ValueError("Participant strategy requires a non-empty name")
    params = value.get("params", {}) or {}
    if not isinstance(params, dict):
        raise TypeError("Participant strategy params must be a mapping")
    return {"name": str(value["name"]), "params": dict(params)}


def _validate_strategy_state(state: Any, strategy_name: str) -> dict[str, Any]:
    if not isinstance(state, dict):
        raise TypeError(f"Strategy {strategy_name!r} state must be a mapping")
    try:
        json.dumps(state, allow_nan=False)
    except (TypeError, ValueError) as error:
        raise ValueError(
            f"Strategy {strategy_name!r} state must be finite and JSON-serializable"
        ) from error
    return dict(state)


def _participants(config: dict[str, Any], values: dict[str, dict[str, float]]) -> list[dict[str, Any]]:
    default_strategy = _strategy_config(config.get("default_strategy", "strategy.truthful"))
    raw = config.get("participants")
    if raw is None:
        raw = [{"buyer_id": buyer} for buyer in sorted(values)]
    if not isinstance(raw, list) or not raw:
        raise ValueError("simulation.participants must be a non-empty list")
    output = []
    seen = set()
    for index, source in enumerate(raw):
        if not isinstance(source, dict):
            raise TypeError(f"simulation.participants[{index}] must be a mapping")
        buyer = str(source.get("buyer_id", source.get("id", ""))).strip()
        if not buyer or buyer in seen:
            raise ValueError(f"Participant buyer_id must be non-empty and unique: {buyer!r}")
        if buyer not in values:
            raise ValueError(f"Participant {buyer!r} has no valuation records")
        seen.add(buyer)
        products = source.get("products", sorted(values[buyer]))
        if not isinstance(products, list) or not products:
            raise ValueError(f"Participant {buyer!r} products must be a non-empty list")
        unknown = [str(product) for product in products if str(product) not in values[buyer]]
        if unknown:
            raise ValueError(f"Participant {buyer!r} has no values for products {unknown}")
        participant_context = source.get("context", {}) or {}
        if not isinstance(participant_context, dict):
            raise TypeError(f"Participant {buyer!r} context must be a mapping")
        output.append(
            {
                "buyer_id": buyer,
                "products": [str(product) for product in products],
                "strategy": _strategy_config(source.get("strategy", default_strategy)),
                "context": dict(participant_context),
            }
        )
    return output


def _rounds(config: dict[str, Any]) -> list[dict[str, Any]]:
    raw = config.get("rounds")
    if raw is None:
        count = int(config.get("num_rounds", 10))
        if count <= 0:
            raise ValueError("simulation.num_rounds must be positive")
        return [{"id": f"round_{index}"} for index in range(count)]
    if not isinstance(raw, list) or not raw:
        raise ValueError("simulation.rounds must be a non-empty list")
    output = []
    seen = set()
    for index, source in enumerate(raw):
        if not isinstance(source, dict):
            raise TypeError(f"simulation.rounds[{index}] must be a mapping")
        row = dict(source)
        identifier = str(row.get("id", f"round_{index}")).strip()
        if not identifier or identifier in seen:
            raise ValueError(f"Simulation round IDs must be non-empty and unique: {identifier!r}")
        seen.add(identifier)
        row["id"] = identifier
        output.append(row)
    return output


def _buyer_observations(
    result: PricingResult,
    values: dict[str, dict[str, float]],
    participants: list[dict[str, Any]],
    submitted: set[tuple[str, str]],
) -> dict[str, dict[str, dict[str, Any]]]:
    output = {}
    for participant in participants:
        buyer = participant["buyer_id"]
        allocated = [str(product) for product in result.allocation.get(buyer, [])]
        payment = float(result.payments.get(buyer, 0.0))
        observations = {}
        for product in participant["products"]:
            accepted = product in allocated
            identifiable = not accepted or len(allocated) == 1
            item_payment = payment if accepted and identifiable else (0.0 if not accepted else None)
            utility = (
                float(values[buyer][product]) - float(item_payment)
                if accepted and item_payment is not None
                else (0.0 if not accepted else None)
            )
            observations[product] = {
                "participated": (buyer, product) in submitted,
                "accepted": accepted,
                "payment": item_payment,
                "payment_identifiable": identifiable,
                "true_value": float(values[buyer][product]),
                "utility": utility,
            }
        output[buyer] = observations
    return output


def run_simulation(
    config_path: str,
    values_path: str | None = None,
    output_dir: str | None = None,
) -> dict[str, Any]:
    """Run stateful bidding policies against an existing Pricing mechanism."""

    import_builtin_mechanisms()
    import_builtin_strategies()
    loaded = load_yaml(config_path)
    if not isinstance(loaded, dict) or "simulation" not in loaded:
        raise KeyError("Simulation config must contain a top-level 'simulation' mapping")
    config = loaded["simulation"]
    if not isinstance(config, dict):
        raise TypeError("Top-level simulation configuration must be a mapping")
    resolved_values = values_path or config.get("values")
    if not resolved_values:
        raise ValueError("Simulation requires a valuation artifact")
    values_file = Path(resolved_values)
    if not values_file.is_absolute() and not values_path:
        values_file = Path(config_path).parent / values_file
    if not values_file.is_file():
        raise FileNotFoundError(f"Valuation artifact not found: {values_file}")
    with values_file.open("r", encoding="utf-8") as stream:
        value_payload = json.load(stream)
    input_schema = value_payload.get("schema_version")
    if input_schema not in SUPPORTED_VALUATION_SCHEMAS:
        raise ValueError(f"Unsupported valuation artifact schema: {input_schema!r}")

    seed = int(config.get("seed", 0))
    discount_factor = float(config.get("discount_factor", 1.0))
    if not 0 <= discount_factor <= 1:
        raise ValueError("simulation.discount_factor must be in [0, 1]")
    task_aggregation = str(config.get("task_aggregation", "error"))
    base_values, _, _ = _build_value_views(value_payload, task_aggregation)
    value_records = _normalize_value_records(value_payload)
    participants = _participants(config, base_values)
    rounds = _rounds(config)
    mechanism_cfg = config.get("mechanism")
    if not isinstance(mechanism_cfg, dict) or not mechanism_cfg.get("name"):
        raise ValueError("simulation.mechanism requires a name")
    mechanism_params = mechanism_cfg.get("params", {}) or {}
    if not isinstance(mechanism_params, dict):
        raise TypeError("simulation.mechanism.params must be a mapping")
    mechanism = get_mechanism(str(mechanism_cfg["name"]))(**mechanism_params)
    strategies = {
        participant["buyer_id"]: get_strategy(participant["strategy"]["name"])(
            **participant["strategy"]["params"]
        )
        for participant in participants
    }
    strategy_states: dict[str, dict[str, dict[str, Any]]] = {}
    for participant in participants:
        buyer = participant["buyer_id"]
        strategy = strategies[buyer]
        if strategy.state_scope not in {"product", "participant"}:
            raise ValueError(f"Strategy {strategy.name!r} has invalid state_scope")
        keys = ["__participant__"] if strategy.state_scope == "participant" else participant["products"]
        strategy_states[buyer] = {key: {} for key in keys}
    observations: dict[str, dict[str, dict[str, Any]]] = {
        participant["buyer_id"]: {} for participant in participants
    }
    handoff = _state_handoff(config.get("state_handoff"))
    carried_mechanism_state: dict[str, Any] = {}
    trace = []
    cumulative: dict[str, float] = defaultdict(float)
    participant_totals = {
        participant["buyer_id"]: {"wins": 0, "payment": 0.0, "true_value": 0.0, "utility": 0.0}
        for participant in participants
    }
    out_dir = ensure_dir(output_dir or config.get("output_dir", "outputs/simulation"))
    run_metadata = start_run("market_simulation", config_path, seed=seed)
    add_input_artifact(run_metadata, values_file, role="valuation_results")

    for round_index, round_cfg in enumerate(rounds):
        round_id = round_cfg["id"]
        values, scaled_records = _scale_values(base_values, value_records, round_cfg)
        active_buyers_cfg = round_cfg.get("active_buyers")
        if active_buyers_cfg is not None and not isinstance(active_buyers_cfg, list):
            raise TypeError("Simulation active_buyers must be a list")
        active_buyers = {
            str(value) for value in (active_buyers_cfg if active_buyers_cfg is not None else values)
        }
        active_products_cfg = round_cfg.get("active_products")
        if active_products_cfg is not None and not isinstance(active_products_cfg, list):
            raise TypeError("Simulation active_products must be a list")
        active_products = (
            {str(value) for value in active_products_cfg}
            if active_products_cfg is not None
            else None
        )
        bids = []
        decision_rows = []
        for participant in participants:
            buyer = participant["buyer_id"]
            if buyer not in active_buyers:
                continue
            products = [
                product
                for product in participant["products"]
                if active_products is None or product in active_products
            ]
            strategy = strategies[buyer]
            for product in products:
                state_key = "__participant__" if strategy.state_scope == "participant" else product
                decision_seed = _stable_seed(seed, round_index, round_id, buyer, product)
                context = {
                    **participant["context"],
                    "buyer_id": buyer,
                    "product_id": product,
                    "round_index": round_index,
                    "round_id": round_id,
                    "num_rounds": len(rounds),
                    "rounds_remaining": len(rounds) - round_index,
                    "num_active_products": len(products),
                }
                decision = strategy.decide(
                    true_value=float(values[buyer][product]),
                    state=dict(strategy_states[buyer][state_key]),
                    observation=observations.get(buyer, {}).get(product),
                    rng=random.Random(decision_seed),
                    context=context,
                )
                if not isinstance(decision, StrategyDecision):
                    raise TypeError(f"Strategy {strategy.name!r} must return StrategyDecision")
                bid_value = float(decision.bid_value)
                if not math.isfinite(bid_value) or bid_value < 0:
                    raise ValueError(f"Strategy {strategy.name!r} produced invalid bid {bid_value!r}")
                strategy_states[buyer][state_key] = _validate_strategy_state(
                    decision.state, strategy.name
                )
                quantity = float(decision.quantity)
                if not math.isfinite(quantity) or quantity < 0:
                    raise ValueError(f"Strategy {strategy.name!r} produced invalid quantity")
                bid = Bid(
                    buyer_id=buyer,
                    product_id=product,
                    bid_value=round(bid_value, 6),
                    quantity=quantity,
                    constraints=decision.constraints,
                    metadata={"strategy": strategy.name, **(decision.metadata or {})},
                )
                bids.append(bid)
                decision_rows.append(
                    {
                        "buyer_id": buyer,
                        "product_id": product,
                        "true_value": float(values[buyer][product]),
                        "bid_value": bid.bid_value,
                        "strategy": strategy.name,
                        "diagnostics": decision.diagnostics,
                        "state_before_outcome": decision.state,
                        "seed": decision_seed,
                    }
                )

        supply = _deep_merge(config.get("supply"), round_cfg.get("supply"))
        demand = _deep_merge(config.get("demand"), round_cfg.get("demand"))
        configured_context = _deep_merge(
            config.get("market_context"), round_cfg.get("market_context")
        )
        received_state = sorted(carried_mechanism_state)
        market_context = _deep_merge(configured_context, carried_mechanism_state)
        market_context.update(
            {
                "value_records": scaled_records,
                "task_values": _task_value_view(scaled_records),
                "task_aggregation": task_aggregation,
                "simulation_seed": _stable_seed(seed, round_index, round_id, "mechanism"),
                "simulation_round": round_index,
            }
        )
        started = time.perf_counter()
        result = mechanism.run(values, bids, supply, demand, market_context)
        runtime = max(0.0, time.perf_counter() - started)
        if not isinstance(result, PricingResult):
            raise TypeError(f"Mechanism {mechanism_cfg['name']!r} must return PricingResult")
        metrics, properties, property_details = measure_outcome(
            result, values=values, bids=bids, supply=supply, demand=demand
        )
        metrics["runtime_seconds"] = runtime
        submitted = {(bid.buyer_id, bid.product_id) for bid in bids}
        observations = _buyer_observations(result, values, participants, submitted)
        for participant in participants:
            buyer = participant["buyer_id"]
            strategy = strategies[buyer]
            allocated = result.allocation.get(buyer, [])
            true_total = sum(float(values[buyer].get(str(product), 0.0)) for product in allocated)
            payment = float(result.payments.get(buyer, 0.0))
            participant_submitted = any((buyer, product) in submitted for product in participant["products"])
            if strategy.state_scope == "participant" and participant_submitted:
                aggregate_observation = {
                    "accepted": bool(allocated),
                    "allocated_products": [str(product) for product in allocated],
                    "payment": payment,
                    "payment_identifiable": True,
                    "true_value": true_total,
                    "utility": true_total - payment,
                }
                strategy_states[buyer]["__participant__"] = _validate_strategy_state(
                    strategy.observe(
                        state=dict(strategy_states[buyer]["__participant__"]),
                        observation=aggregate_observation,
                        context={"round_index": round_index, "round_id": round_id},
                    ),
                    strategy.name,
                )
            elif strategy.state_scope == "product":
                for product in participant["products"]:
                    observation = observations[buyer][product]
                    if not observation["participated"]:
                        continue
                    strategy_states[buyer][product] = _validate_strategy_state(
                        strategy.observe(
                            state=dict(strategy_states[buyer][product]),
                            observation=observation,
                            context={"round_index": round_index, "round_id": round_id},
                        ),
                        strategy.name,
                    )
            participant_totals[buyer]["wins"] += len(allocated)
            participant_totals[buyer]["payment"] += payment
            participant_totals[buyer]["true_value"] += true_total
            participant_totals[buyer]["utility"] += true_total - payment
        for name, value in metrics.items():
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                cumulative[f"cumulative_{name}"] += float(value)
                cumulative[f"discounted_{name}"] += discount_factor**round_index * float(value)
        carried_mechanism_state = {}
        for target, source_path in handoff.items():
            try:
                carried_mechanism_state[target] = _path_get(result.diagnostics, source_path)
            except KeyError as error:
                raise ValueError(
                    f"state_handoff path {source_path!r} is missing after round {round_id!r}"
                ) from error
        trace.append(
            {
                "schema_version": SIMULATION_ROUND_SCHEMA_VERSION,
                "simulation_id": str(config.get("id", "market_simulation")),
                "round_id": round_id,
                "round_index": round_index,
                "decisions": decision_rows,
                "allocation": result.allocation,
                "payments": result.payments,
                "seller_revenue": result.seller_revenue,
                "metrics": metrics,
                "properties": properties,
                "property_details": property_details,
                "observations": observations,
                "strategy_states": deepcopy(strategy_states),
                "mechanism_diagnostics": result.diagnostics,
                "conditions": {
                    "supply": _redact_config(supply),
                    "demand": _redact_config(demand),
                    "market_context": _redact_config(configured_context),
                    "state_received": received_state,
                },
            }
        )

    write_jsonl(out_dir / "simulation_trace.jsonl", trace)
    warnings = []
    if input_schema is None:
        warnings.append("Valuation input has no schema_version; treated as a legacy artifact.")
    payload = {
        "schema_version": SIMULATION_SCHEMA_VERSION,
        "simulation_id": str(config.get("id", "market_simulation")),
        "seed": seed,
        "mechanism": str(mechanism_cfg["name"]),
        "num_rounds": len(rounds),
        "participants": [participant["buyer_id"] for participant in participants],
        "participant_totals": participant_totals,
        "final_strategy_states": strategy_states,
        "sequence_metrics": dict(cumulative),
        "property_summary": {
            name: {
                "passed": sum(row["properties"].get(name) is True for row in trace),
                "failed": sum(row["properties"].get(name) is False for row in trace),
                "not_applicable": sum(row["properties"].get(name) is None for row in trace),
            }
            for name in sorted({name for row in trace for name in row["properties"]})
        },
        "config": _redact_config(config),
        "distribution_id": value_payload.get("distribution_id"),
        "valuation_schema_version": input_schema,
        "artifacts": {
            "trace": {
                "path": "simulation_trace.jsonl",
                "record_count": len(trace),
                "sha256": file_sha256(out_dir / "simulation_trace.jsonl"),
            }
        },
        "run_metadata": finish_run(run_metadata, warnings=warnings),
    }
    write_json(out_dir / "simulation_summary.json", payload)
    return payload
