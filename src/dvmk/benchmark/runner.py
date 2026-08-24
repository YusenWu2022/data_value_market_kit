"""Configuration-driven mechanism benchmark and long-horizon runner."""

from __future__ import annotations

import hashlib
import json
import math
import statistics
import time
from collections import defaultdict
from copy import deepcopy
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from dvmk.core.config import load_yaml
from dvmk.core.io import ensure_dir, write_json, write_jsonl
from dvmk.core.run_metadata import add_input_artifact, file_sha256, finish_run, start_run
from dvmk.pricing.base import PricingResult
from dvmk.pricing.registry import get_mechanism, import_builtin_mechanisms
from dvmk.pricing.runner import (
    SUPPORTED_VALUATION_SCHEMAS,
    _build_bids,
    _build_value_views,
    _normalize_value_records,
)

from .metrics import measure_outcome

BENCHMARK_SCHEMA_VERSION = "dvmk.market_benchmark/v1"
RUN_SCHEMA_VERSION = "dvmk.market_benchmark_run/v1"
SEQUENCE_SCHEMA_VERSION = "dvmk.market_benchmark_sequence/v1"


def _redact_config(value: Any, key: str = "") -> Any:
    sensitive = ("token", "password", "secret", "api_key", "authorization", "credential")
    if any(marker in key.lower() for marker in sensitive):
        return "<redacted>"
    if isinstance(value, dict):
        return {
            str(item_key): _redact_config(item, str(item_key))
            for item_key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_redact_config(item, key) for item in value]
    if isinstance(value, str) and value.startswith(("http://", "https://")):
        parsed = urlsplit(value)
        host = parsed.hostname or ""
        if parsed.port:
            host = f"{host}:{parsed.port}"
        return urlunsplit((parsed.scheme, host, parsed.path, "", ""))
    return value


def _deep_merge(*mappings: dict[str, Any] | None) -> dict[str, Any]:
    output: dict[str, Any] = {}
    for mapping in mappings:
        if mapping is not None and not isinstance(mapping, dict):
            raise TypeError("Benchmark override values must be mappings")
        for key, value in (mapping or {}).items():
            if isinstance(value, dict) and isinstance(output.get(key), dict):
                output[key] = _deep_merge(output[key], value)
            else:
                output[key] = deepcopy(value)
    return output


def _stable_seed(seed: int, *parts: Any) -> int:
    payload = ":".join([str(seed), *(str(part) for part in parts)])
    return int.from_bytes(hashlib.sha256(payload.encode("utf-8")).digest()[:8], "big")


def _identified(items: Any, kind: str, default: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = default if items is None else items
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"benchmark.{kind} must be a non-empty list")
    normalized = []
    seen = set()
    for index, item in enumerate(rows):
        if not isinstance(item, dict):
            raise TypeError(f"benchmark.{kind}[{index}] must be a mapping")
        row = dict(item)
        identifier = str(row.get("id", f"{kind}_{index}")).strip()
        if not identifier or identifier in seen:
            raise ValueError(f"benchmark.{kind} IDs must be non-empty and unique: {identifier!r}")
        seen.add(identifier)
        row["id"] = identifier
        normalized.append(row)
    return normalized


def _mechanisms(config: dict[str, Any]) -> list[dict[str, Any]]:
    rows = _identified(config.get("mechanisms"), "mechanisms", [])
    output = []
    for row in rows:
        nested = row.get("mechanism", {}) or {}
        if not isinstance(nested, dict):
            raise TypeError(f"Benchmark mechanism {row['id']!r} 'mechanism' must be a mapping")
        name = str(row.get("name", nested.get("name", ""))).strip()
        if not name:
            raise ValueError(f"Benchmark mechanism {row['id']!r} requires a name")
        output.append(
            {
                **row,
                "name": name,
                "params": _deep_merge(nested.get("params"), row.get("params")),
            }
        )
    return output


def _finite_multiplier(value: Any, label: str) -> float:
    result = float(value)
    if not math.isfinite(result) or result < 0:
        raise ValueError(f"{label} must be a finite non-negative number")
    return result


def _scale_values(
    base_values: dict[str, dict[str, float]],
    records: list[dict[str, Any]],
    round_cfg: dict[str, Any],
) -> tuple[dict[str, dict[str, float]], list[dict[str, Any]]]:
    global_scale = _finite_multiplier(round_cfg.get("value_multiplier", 1.0), "value_multiplier")
    buyer_scales = {
        str(key): _finite_multiplier(value, f"buyer_value_multipliers.{key}")
        for key, value in (round_cfg.get("buyer_value_multipliers", {}) or {}).items()
    }
    product_scales = {
        str(key): _finite_multiplier(value, f"product_value_multipliers.{key}")
        for key, value in (round_cfg.get("product_value_multipliers", {}) or {}).items()
    }

    def scale(buyer: str, product: str) -> float:
        return global_scale * buyer_scales.get(buyer, 1.0) * product_scales.get(product, 1.0)

    values = {
        buyer: {
            product: float(value) * scale(buyer, product)
            for product, value in products.items()
        }
        for buyer, products in base_values.items()
    }
    scaled_records = []
    for source in records:
        row = dict(source)
        row["value"] = float(row["value"]) * scale(row["user_id"], row["product_id"])
        scaled_records.append(row)
    return values, scaled_records


def _task_value_view(records: list[dict[str, Any]]) -> dict[str, dict[str, dict[str, float]]]:
    output: dict[str, dict[str, dict[str, float]]] = {}
    for row in records:
        output.setdefault(row["user_id"], {}).setdefault(row["task_id"], {})[
            row["product_id"]
        ] = float(row["value"])
    return output


def _state_handoff(value: Any) -> dict[str, str]:
    if value is None:
        return {}
    if isinstance(value, list):
        return {str(item): str(item) for item in value}
    if isinstance(value, dict):
        return {str(target): str(source) for target, source in value.items()}
    raise TypeError("state_handoff must be a list or target-to-diagnostic-path mapping")


def _path_get(value: Any, path: str) -> Any:
    current = value
    for part in path.split("."):
        if not isinstance(current, dict) or part not in current:
            raise KeyError(path)
        current = current[part]
    return deepcopy(current)


def _aggregate(rows: list[dict[str, Any]], metric_field: str) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[(row["instance_id"], row["mechanism_id"], row["bid_policy_id"])].append(row)
    output = []
    for (instance_id, mechanism_id, policy_id), group in sorted(grouped.items()):
        metric_names = sorted(
            {
                name
                for row in group
                for name, value in row[metric_field].items()
                if isinstance(value, (int, float)) and not isinstance(value, bool)
            }
        )
        metrics = {}
        for name in metric_names:
            values = [
                float(row[metric_field][name])
                for row in group
                if isinstance(row[metric_field].get(name), (int, float))
                and not isinstance(row[metric_field].get(name), bool)
            ]
            metrics[name] = {
                "mean": sum(values) / len(values),
                "std": statistics.pstdev(values) if len(values) > 1 else 0.0,
                "min": min(values),
                "max": max(values),
                "observations": len(values),
            }
        output.append(
            {
                "instance_id": instance_id,
                "mechanism_id": mechanism_id,
                "bid_policy_id": policy_id,
                "observations": len(group),
                "metrics": metrics,
            }
        )
    return output


def _property_summary(runs: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    names = sorted({name for row in runs for name in row["properties"]})
    return {
        name: {
            "passed": sum(row["properties"].get(name) is True for row in runs),
            "failed": sum(row["properties"].get(name) is False for row in runs),
            "not_applicable": sum(row["properties"].get(name) is None for row in runs),
        }
        for name in names
    }


def run_benchmark(
    config_path: str,
    values_path: str | None = None,
    output_dir: str | None = None,
) -> dict[str, Any]:
    """Compare pricing mechanisms and strategies over reproducible market rounds."""

    import_builtin_mechanisms()
    loaded = load_yaml(config_path)
    if not isinstance(loaded, dict) or "benchmark" not in loaded:
        raise KeyError("Benchmark config must contain a top-level 'benchmark' mapping")
    config = loaded["benchmark"]
    if not isinstance(config, dict):
        raise TypeError("Top-level benchmark configuration must be a mapping")
    raw_instances = config.get("instances")
    if raw_instances is None:
        instance_cfgs = [{"id": "default", "values": values_path or config.get("values")}]
    else:
        instance_cfgs = _identified(raw_instances, "instances", [])
        if values_path:
            if len(instance_cfgs) != 1:
                raise ValueError("--values can only override a benchmark with one instance")
            instance_cfgs[0]["values"] = values_path

    seed = int(config.get("seed", 0))
    repetitions = int(config.get("repetitions", 1))
    if repetitions <= 0:
        raise ValueError("benchmark.repetitions must be positive")
    discount_factor = float(config.get("discount_factor", 1.0))
    if not 0 <= discount_factor <= 1:
        raise ValueError("benchmark.discount_factor must be in [0, 1]")
    mechanisms = _mechanisms(config)
    policies = _identified(
        config.get("bid_policies"), "bid_policies", [{"id": "truthful", "mode": "truthful"}]
    )
    rounds = _identified(config.get("rounds"), "rounds", [{"id": "round_0"}])

    task_aggregation = str(config.get("task_aggregation", "error"))
    out_dir = ensure_dir(output_dir or config.get("output_dir", "outputs/benchmark"))
    run_metadata = start_run("market_benchmark", config_path, seed=seed)
    prepared_instances = []
    warnings = []
    for instance_cfg in instance_cfgs:
        resolved_values = instance_cfg.get("values", config.get("values"))
        if not resolved_values:
            raise ValueError(
                f"Benchmark instance {instance_cfg['id']!r} requires a valuation artifact"
            )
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
        if input_schema is None:
            warnings.append(
                f"Instance {instance_cfg['id']!r} valuation input has no schema_version; "
                "treated as a legacy artifact."
            )
        base_values, _, selections = _build_value_views(value_payload, task_aggregation)
        prepared_instances.append(
            {
                "config": instance_cfg,
                "path": values_file,
                "payload": value_payload,
                "base_values": base_values,
                "selections": selections,
                "records": _normalize_value_records(value_payload),
            }
        )
        add_input_artifact(
            run_metadata, values_file, role=f"valuation_results:{instance_cfg['id']}"
        )
    run_rows = []
    sequence_rows = []

    for instance in prepared_instances:
        instance_cfg = instance["config"]
        instance_id = instance_cfg["id"]
        base_values = instance["base_values"]
        selections = instance["selections"]
        value_records = instance["records"]
        for mechanism_cfg in mechanisms:
            mechanism_id = mechanism_cfg["id"]
            for policy in policies:
                policy_id = policy["id"]
                bid_cfg = {key: value for key, value in policy.items() if key != "id"}
                for repetition in range(repetitions):
                    carried_state: dict[str, Any] = {}
                    sequence_metrics: dict[str, float] = defaultdict(float)
                    property_pass = True
                    handoff = _state_handoff(
                        mechanism_cfg.get("state_handoff", config.get("state_handoff"))
                    )
                    for round_index, round_cfg in enumerate(rounds):
                        round_id = round_cfg["id"]
                        value_cfg = _deep_merge(instance_cfg, round_cfg)
                        values, scaled_records = _scale_values(
                            base_values, value_records, value_cfg
                        )
                        effective_bid_cfg = _deep_merge(
                            bid_cfg, value_cfg.get("bid_policy")
                        )
                        bids = _build_bids({"bids": effective_bid_cfg}, values, selections)
                        active_buyers = value_cfg.get("active_buyers")
                        active_products = value_cfg.get("active_products")
                        if active_buyers is not None:
                            if not isinstance(active_buyers, list):
                                raise TypeError("active_buyers must be a list")
                            allowed_buyers = {str(value) for value in active_buyers}
                            bids = [bid for bid in bids if bid.buyer_id in allowed_buyers]
                        if active_products is not None:
                            if not isinstance(active_products, list):
                                raise TypeError("active_products must be a list")
                            allowed_products = {str(value) for value in active_products}
                            bids = [bid for bid in bids if bid.product_id in allowed_products]
                        supply = _deep_merge(
                            config.get("supply"),
                            instance_cfg.get("supply"),
                            mechanism_cfg.get("supply"),
                            round_cfg.get("supply"),
                        )
                        demand = _deep_merge(
                            config.get("demand"),
                            instance_cfg.get("demand"),
                            mechanism_cfg.get("demand"),
                            round_cfg.get("demand"),
                        )
                        configured_market_context = _deep_merge(
                            config.get("market_context"),
                            instance_cfg.get("market_context"),
                            mechanism_cfg.get("market_context"),
                            round_cfg.get("market_context"),
                        )
                        market_context = _deep_merge(
                            configured_market_context,
                            carried_state,
                        )
                        round_seed = _stable_seed(
                            seed,
                            instance_id,
                            mechanism_id,
                            policy_id,
                            repetition,
                            round_index,
                            round_id,
                        )
                        market_context.update(
                            {
                                "value_records": scaled_records,
                                "task_values": _task_value_view(scaled_records),
                                "task_aggregation": task_aggregation,
                                "benchmark_seed": round_seed,
                                "benchmark_round": round_index,
                                "benchmark_instance": instance_id,
                            }
                        )
                        mechanism = get_mechanism(mechanism_cfg["name"])(
                            **mechanism_cfg.get("params", {})
                        )
                        started = time.perf_counter()
                        result = mechanism.run(values, bids, supply, demand, market_context)
                        if not isinstance(result, PricingResult):
                            raise TypeError(
                                f"Mechanism {mechanism_cfg['name']!r} must return PricingResult"
                            )
                        runtime = max(0.0, time.perf_counter() - started)
                        metrics, properties, property_details = measure_outcome(
                            result, values=values, bids=bids, supply=supply, demand=demand
                        )
                        metrics["runtime_seconds"] = runtime
                        row = {
                            "schema_version": RUN_SCHEMA_VERSION,
                            "benchmark_id": str(config.get("id", "market_benchmark")),
                            "instance_id": instance_id,
                            "distribution_id": instance["payload"].get("distribution_id"),
                            "mechanism_id": mechanism_id,
                            "mechanism": mechanism_cfg["name"],
                            "bid_policy_id": policy_id,
                            "round_id": round_id,
                            "round_index": round_index,
                            "repetition": repetition,
                            "seed": round_seed,
                            "value_multiplier": float(value_cfg.get("value_multiplier", 1.0)),
                            "conditions": {
                                "buyer_value_multipliers": _redact_config(
                                    value_cfg.get("buyer_value_multipliers", {})
                                ),
                                "product_value_multipliers": _redact_config(
                                    value_cfg.get("product_value_multipliers", {})
                                ),
                                "active_buyers": value_cfg.get("active_buyers"),
                                "active_products": value_cfg.get("active_products"),
                                "bid_policy": _redact_config(effective_bid_cfg),
                                "mechanism_params": _redact_config(
                                    mechanism_cfg.get("params", {})
                                ),
                                "supply": _redact_config(supply),
                                "demand": _redact_config(demand),
                                "market_context": _redact_config(configured_market_context),
                                "state_handoff": handoff,
                                "state_received": sorted(carried_state),
                            },
                            "metrics": metrics,
                            "properties": properties,
                            "property_details": property_details,
                            "allocation": result.allocation,
                            "payments": result.payments,
                            "seller_revenue": result.seller_revenue,
                            "diagnostics": result.diagnostics,
                        }
                        run_rows.append(row)
                        for name, value in metrics.items():
                            if isinstance(value, (int, float)) and not isinstance(value, bool):
                                sequence_metrics[f"cumulative_{name}"] += float(value)
                                sequence_metrics[f"discounted_{name}"] += (
                                    discount_factor**round_index * float(value)
                                )
                        property_pass = property_pass and all(
                            value is not False for value in properties.values()
                        )
                        carried_state = {}
                        for target, source_path in handoff.items():
                            try:
                                carried_state[target] = _path_get(
                                    result.diagnostics, source_path
                                )
                            except KeyError as error:
                                raise ValueError(
                                    f"state_handoff path {source_path!r} is missing from "
                                    f"{mechanism_id!r} diagnostics after round {round_id!r}"
                                ) from error

                    sequence_rows.append(
                        {
                            "schema_version": SEQUENCE_SCHEMA_VERSION,
                            "benchmark_id": str(config.get("id", "market_benchmark")),
                            "instance_id": instance_id,
                            "distribution_id": instance["payload"].get("distribution_id"),
                            "mechanism_id": mechanism_id,
                            "mechanism": mechanism_cfg["name"],
                            "bid_policy_id": policy_id,
                            "repetition": repetition,
                            "num_rounds": len(rounds),
                            "discount_factor": discount_factor,
                            "metrics": dict(sequence_metrics),
                            "all_applicable_properties_passed": property_pass,
                        }
                    )

    write_jsonl(out_dir / "benchmark_runs.jsonl", run_rows)
    write_jsonl(out_dir / "benchmark_sequences.jsonl", sequence_rows)
    schemas = {
        instance["config"]["id"]: instance["payload"].get("schema_version")
        for instance in prepared_instances
    }
    distribution_ids = {
        instance["config"]["id"]: instance["payload"].get("distribution_id")
        for instance in prepared_instances
    }
    payload = {
        "schema_version": BENCHMARK_SCHEMA_VERSION,
        "benchmark_id": str(config.get("id", "market_benchmark")),
        "seed": seed,
        "config": _redact_config(config),
        "valuation_schema_versions": schemas,
        "distribution_ids": distribution_ids,
        "valuation_schema_version": next(iter(schemas.values())) if len(schemas) == 1 else None,
        "distribution_id": (
            next(iter(distribution_ids.values())) if len(distribution_ids) == 1 else None
        ),
        "task_aggregation": task_aggregation,
        "dimensions": {
            "instances": [item["config"]["id"] for item in prepared_instances],
            "mechanisms": [item["id"] for item in mechanisms],
            "bid_policies": [item["id"] for item in policies],
            "rounds": [item["id"] for item in rounds],
            "repetitions": repetitions,
        },
        "run_count": len(run_rows),
        "sequence_count": len(sequence_rows),
        "run_aggregates": _aggregate(run_rows, "metrics"),
        "sequence_aggregates": _aggregate(sequence_rows, "metrics"),
        "property_summary": _property_summary(run_rows),
        "artifacts": {
            "runs": {
                "path": "benchmark_runs.jsonl",
                "record_count": len(run_rows),
                "sha256": file_sha256(out_dir / "benchmark_runs.jsonl"),
            },
            "sequences": {
                "path": "benchmark_sequences.jsonl",
                "record_count": len(sequence_rows),
                "sha256": file_sha256(out_dir / "benchmark_sequences.jsonl"),
            },
        },
        "run_metadata": finish_run(run_metadata, warnings=warnings),
    }
    write_json(out_dir / "market_benchmark.json", payload)
    return payload
