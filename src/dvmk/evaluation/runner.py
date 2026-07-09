from pathlib import Path
from typing import Any, Dict, List
from dvmk.core.config import load_yaml
from dvmk.core.io import read_jsonl, write_json, ensure_dir
from .registry import get_metric, import_builtin_metrics


def _load_data_sources(config: Dict[str, Any]) -> Dict[str, Any]:
    sources = config.get("data_sources", {})
    data = {}
    for key, path in sources.items():
        data[key] = read_jsonl(path)
    return data


def run_evaluation(config_path: str, output_dir: str | None = None) -> Dict[str, Any]:
    import_builtin_metrics()
    config = load_yaml(config_path)
    eval_cfg = config["evaluation"]
    out_dir = ensure_dir(output_dir or eval_cfg.get("output_dir", "outputs/evaluation"))
    data = _load_data_sources(eval_cfg)

    results = []
    vector = {}
    for item in eval_cfg.get("metrics", []):
        metric_name = item["name"]
        params = item.get("params", {})
        metric_cls = get_metric(metric_name)
        metric = metric_cls(**params)
        source_key = item.get("source", metric.modality)
        metric_data = data.get(source_key, [])
        result = metric.compute(metric_data, metadata=None, context=eval_cfg.get("context", {}))
        results.append(result.to_dict())
        vector[result.name] = result.value
        alias = item.get("alias")
        if alias:
            vector[alias] = result.value

    product_id = eval_cfg.get("product_id", "product")
    payload = {
        "product_id": product_id,
        "evaluation_name": eval_cfg.get("name", "evaluation"),
        "metrics": vector,
        "metric_results": results,
    }
    write_json(out_dir / "evaluation_vector.json", payload)
    write_json(out_dir / "metric_results.json", results)
    return payload
