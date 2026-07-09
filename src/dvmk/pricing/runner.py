from dvmk.core.config import load_yaml
from dvmk.core.io import write_json, ensure_dir
from .base import Bid
from .registry import get_mechanism, import_builtin_mechanisms


def _build_values(value_payload):
    values = {}
    for row in value_payload.get("values", []):
        values.setdefault(row["user_id"], {})[row["product_id"]] = float(row["value"])
    return values


def _build_bids(config, values):
    mode = config.get("bids", {}).get("mode", "truthful")
    shading = float(config.get("bids", {}).get("shading", 1.0))
    bids = []
    for buyer_id, product_values in values.items():
        for product_id, value in product_values.items():
            bid_value = value if mode == "truthful" else value * shading
            bids.append(Bid(buyer_id=buyer_id, product_id=product_id, bid_value=round(bid_value, 6)))
    return bids


def run_pricing(config_path: str, values_path: str, output_dir: str | None = None):
    import_builtin_mechanisms()
    config = load_yaml(config_path)["pricing"]
    out_dir = ensure_dir(output_dir or config.get("output_dir", "outputs/pricing"))
    import json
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
    write_json(out_dir / "payments.json", payload)
    return payload
