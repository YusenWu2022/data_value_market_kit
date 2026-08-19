from dvmk.core.config import load_yaml
from dvmk.core.io import ensure_dir, write_json

from .registry import get_valuator, import_builtin_valuators


def run_valuation(config_path: str, eval_vector_path: str, output_dir: str | None = None):
    import_builtin_valuators()
    config = load_yaml(config_path)["valuation"]
    out_dir = ensure_dir(output_dir or config.get("output_dir", "outputs/valuation"))
    eval_payload = (
        load_yaml(eval_vector_path) if str(eval_vector_path).endswith((".yaml", ".yml")) else None
    )
    if eval_payload is None:
        import json

        with open(eval_vector_path, "r", encoding="utf-8") as f:
            eval_payload = json.load(f)
    vector = eval_payload["metrics"]
    product_id = eval_payload.get("product_id", config.get("product_id", "product"))

    valuator_cfg = config["value_function"]
    valuator_cls = get_valuator(valuator_cfg["name"])
    valuator = valuator_cls(**valuator_cfg.get("params", {}))

    results = []
    for user in config.get("users", []):
        for task in config.get("tasks", []):
            task_ctx = dict(task)
            task_ctx["product_id"] = product_id
            res = valuator.value(
                evaluation_vector=vector,
                user_context=user,
                task_context=task_ctx,
                rights_bundle=config.get("rights_bundle", {}),
                cost_context=config.get("cost_context", {}),
            )
            results.append(res.to_dict())

    payload = {"product_id": product_id, "values": results}
    if eval_payload.get("distribution_id") is not None:
        payload["distribution_id"] = eval_payload["distribution_id"]
    if eval_payload.get("evaluation_name") is not None:
        payload["evaluation_name"] = eval_payload["evaluation_name"]
    write_json(out_dir / "value_results.json", payload)
    return payload
