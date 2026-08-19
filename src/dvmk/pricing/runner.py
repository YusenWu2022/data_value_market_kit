from __future__ import annotations

import json
from typing import Any, Dict, List

from dvmk.core.config import load_yaml
from dvmk.core.io import ensure_dir, write_json

from .base import Bid
from .registry import get_mechanism, import_builtin_mechanisms


def _build_values(value_payload: Dict[str, Any]) -> Dict[str, Dict[str, float]]:
    values: Dict[str, Dict[str, float]] = {}
    for row in value_payload.get("values", []):
        values.setdefault(row["user_id"], {})[row["product_id"]] = float(row["value"])
    return values


def _build_bids(config: Dict[str, Any], values: Dict[str, Dict[str, float]]) -> List[Bid]:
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
                )
            )
        return bids

    mode = bid_cfg.get("mode", "truthful")
    shading = float(bid_cfg.get("shading", 1.0))
    noise = float(bid_cfg.get("additive_noise", 0.0))

    bids = []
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
                )
            )
    return bids


def run_pricing(config_path: str, values_path: str, output_dir: str | None = None):
    import_builtin_mechanisms()
    config = load_yaml(config_path)["pricing"]
    out_dir = ensure_dir(output_dir or config.get("output_dir", "outputs/pricing"))

    with open(values_path, "r", encoding="utf-8") as f:
        value_payload = json.load(f)

    values = _build_values(value_payload)
    bids = _build_bids(config, values)

    mech_cfg = config["mechanism"]
    mech_cls = get_mechanism(mech_cfg["name"])
    mechanism = mech_cls(**mech_cfg.get("params", {}))
    result = mechanism.run(
        values=values,
        bids=bids,
        supply=config.get("supply", {}),
        demand=config.get("demand", {}),
        market_context=config.get("market_context", {}),
    )

    payload = result.to_dict()
    payload["bids"] = [b.__dict__ for b in bids]
    payload["product_id"] = value_payload.get("product_id")
    if value_payload.get("distribution_id") is not None:
        payload["distribution_id"] = value_payload["distribution_id"]
    write_json(out_dir / "payments.json", payload)
    return payload
