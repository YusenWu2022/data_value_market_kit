from __future__ import annotations

import json
import math
from collections import defaultdict
from typing import Any, Dict, List

from dvmk.core.config import load_yaml
from dvmk.core.io import ensure_dir, write_json
from dvmk.core.run_metadata import add_input_artifact, finish_run, start_run

from .base import Bid
from .registry import get_mechanism, import_builtin_mechanisms

PRICING_SCHEMA_VERSION = "dvmk.pricing/v2"
SUPPORTED_VALUATION_SCHEMAS = {None, "dvmk.valuation/v1", "dvmk.valuation/v2"}
TASK_AGGREGATIONS = {"error", "max", "sum", "mean", "first", "last"}


def _normalize_value_records(value_payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    records = []
    for index, source in enumerate(value_payload.get("values", [])):
        if not isinstance(source, dict):
            raise TypeError(f"Valuation row {index} must be a mapping")
        missing = {"user_id", "product_id", "value"} - source.keys()
        if missing:
            raise ValueError(f"Valuation row {index} is missing {sorted(missing)}")
        row = dict(source)
        row["user_id"] = str(row["user_id"])
        row["product_id"] = str(row["product_id"])
        row["task_id"] = str(row.get("task_id", "task"))
        row["value"] = float(row["value"])
        if not math.isfinite(row["value"]):
            raise ValueError(f"Valuation row {index} has non-finite value {row['value']!r}")
        records.append(row)
    return records


def _build_value_views(
    value_payload: Dict[str, Any],
    task_aggregation: str = "error",
) -> tuple[Dict[str, Dict[str, float]], Dict[str, Dict[str, Dict[str, float]]], dict]:
    if task_aggregation not in TASK_AGGREGATIONS:
        raise ValueError(
            f"task_aggregation must be one of {sorted(TASK_AGGREGATIONS)}, "
            f"got {task_aggregation!r}"
        )
    records = _normalize_value_records(value_payload)
    grouped = defaultdict(list)
    task_values: Dict[str, Dict[str, Dict[str, float]]] = {}
    for row in records:
        buyer_id = row["user_id"]
        task_id = row["task_id"]
        product_id = row["product_id"]
        if product_id in task_values.setdefault(buyer_id, {}).setdefault(task_id, {}):
            raise ValueError(
                f"Duplicate valuation for buyer={buyer_id!r}, task={task_id!r}, "
                f"product={product_id!r}"
            )
        task_values[buyer_id][task_id][product_id] = row["value"]
        grouped[(buyer_id, product_id)].append(row)

    values: Dict[str, Dict[str, float]] = {}
    selections = {}
    for (buyer_id, product_id), rows in grouped.items():
        task_ids = [row["task_id"] for row in rows]
        currencies = {str(row["currency"]) for row in rows if row.get("currency") is not None}
        if len(currencies) > 1:
            raise ValueError(
                f"Cannot aggregate different currencies for buyer={buyer_id!r}, "
                f"product={product_id!r}: {sorted(currencies)}"
            )
        if len(rows) > 1 and task_aggregation == "error":
            raise ValueError(
                f"Multiple task valuations exist for buyer={buyer_id!r}, product={product_id!r}: "
                f"{task_ids}. Set pricing.task_aggregation explicitly to max, sum, mean, first, "
                "or last; values are never silently overwritten."
            )
        if len(rows) == 1 or task_aggregation == "first":
            value = rows[0]["value"]
            selected_task = rows[0]["task_id"]
        elif task_aggregation == "last":
            value = rows[-1]["value"]
            selected_task = rows[-1]["task_id"]
        elif task_aggregation == "max":
            selected = max(rows, key=lambda row: (row["value"], row["task_id"]))
            value = selected["value"]
            selected_task = selected["task_id"]
        elif task_aggregation == "sum":
            value = sum(row["value"] for row in rows)
            selected_task = None
        elif task_aggregation == "mean":
            value = sum(row["value"] for row in rows) / len(rows)
            selected_task = None
        else:  # one row with task_aggregation="error"
            value = rows[0]["value"]
            selected_task = rows[0]["task_id"]
        values.setdefault(buyer_id, {})[product_id] = float(value)
        selections[(buyer_id, product_id)] = {
            "task_id": selected_task,
            "task_ids": task_ids,
            "aggregation": task_aggregation if len(rows) > 1 else "single",
        }
    return values, task_values, selections


def _build_values(
    value_payload: Dict[str, Any], task_aggregation: str = "error"
) -> Dict[str, Dict[str, float]]:
    """Backward-compatible legacy matrix without silently dropping task values."""

    values, _, _ = _build_value_views(value_payload, task_aggregation)
    return values


def _build_bids(
    config: Dict[str, Any],
    values: Dict[str, Dict[str, float]],
    selections: dict | None = None,
) -> List[Bid]:
    bid_cfg = config.get("bids", {}) or {}

    if "entries" in bid_cfg:
        bids = []
        for row in bid_cfg.get("entries", []):
            bids.append(
                Bid(
                    buyer_id=str(row["buyer_id"]),
                    product_id=str(row["product_id"]),
                    bid_value=round(float(row["bid_value"]), 6),
                    quantity=float(row.get("quantity", 1.0)),
                    constraints=row.get("constraints"),
                    task_id=str(row["task_id"]) if row.get("task_id") is not None else None,
                    metadata=row.get("metadata"),
                )
            )
        return bids

    mode = bid_cfg.get("mode", "truthful")
    shading = float(bid_cfg.get("shading", 1.0))
    noise = float(bid_cfg.get("additive_noise", 0.0))

    bids = []
    selections = selections or {}
    for buyer_id, product_values in values.items():
        for product_id, value in product_values.items():
            if mode == "truthful":
                bid_value = value
            elif mode in {"shaded", "shade"}:
                bid_value = value * shading
            else:
                raise ValueError(f"Unsupported bid mode: {mode}")

            bid_value += noise
            bids.append(
                Bid(
                    buyer_id=buyer_id,
                    product_id=product_id,
                    bid_value=round(max(0.0, bid_value), 6),
                    task_id=selections.get((buyer_id, product_id), {}).get("task_id"),
                    metadata={
                        "task_ids": selections.get((buyer_id, product_id), {}).get(
                            "task_ids", []
                        ),
                        "task_aggregation": selections.get((buyer_id, product_id), {}).get(
                            "aggregation", "unknown"
                        ),
                    },
                )
            )
    return bids


def run_pricing(config_path: str, values_path: str, output_dir: str | None = None):
    import_builtin_mechanisms()
    config = load_yaml(config_path)["pricing"]
    out_dir = ensure_dir(output_dir or config.get("output_dir", "outputs/pricing"))
    seed = int(config.get("seed", 0))
    run_metadata = start_run("pricing", config_path, seed=seed)
    add_input_artifact(run_metadata, values_path, role="valuation_results")

    with open(values_path, "r", encoding="utf-8") as f:
        value_payload = json.load(f)

    input_schema = value_payload.get("schema_version")
    if input_schema not in SUPPORTED_VALUATION_SCHEMAS:
        raise ValueError(f"Unsupported valuation artifact schema: {input_schema!r}")
    warnings = []
    if input_schema is None:
        warnings.append("Valuation input has no schema_version; treated as a legacy artifact.")

    task_aggregation = str(config.get("task_aggregation", "error"))
    values, task_values, selections = _build_value_views(value_payload, task_aggregation)
    bids = _build_bids(config, values, selections)

    mech_cfg = config["mechanism"]
    mech_cls = get_mechanism(mech_cfg["name"])
    mechanism = mech_cls(**mech_cfg.get("params", {}))
    market_context = dict(config.get("market_context", {}))
    market_context["value_records"] = _normalize_value_records(value_payload)
    market_context["task_values"] = task_values
    market_context["task_aggregation"] = task_aggregation
    result = mechanism.run(
        values=values,
        bids=bids,
        supply=config.get("supply", {}),
        demand=config.get("demand", {}),
        market_context=market_context,
    )

    payload = result.to_dict()
    payload["schema_version"] = PRICING_SCHEMA_VERSION
    payload["bids"] = [b.__dict__ for b in bids]
    payload["value_records"] = market_context["value_records"]
    payload["task_values"] = task_values
    payload["task_aggregation"] = task_aggregation
    payload["product_id"] = value_payload.get("product_id")
    if value_payload.get("distribution_id") is not None:
        payload["distribution_id"] = value_payload["distribution_id"]
    payload["run_metadata"] = finish_run(run_metadata, warnings=warnings)
    write_json(out_dir / "payments.json", payload)
    return payload
