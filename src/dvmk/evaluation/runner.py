import hashlib
import json
from pathlib import Path
from typing import Any, Dict

from dvmk.core.config import load_yaml
from dvmk.core.io import ensure_dir, read_jsonl, write_json

from .registry import get_metric, import_builtin_metrics


def _canonical_records_sha256(records: list[dict[str, Any]]) -> str:
    digest = hashlib.sha256()
    for row in records:
        digest.update(json.dumps(row, ensure_ascii=False, sort_keys=True).encode("utf-8"))
        digest.update(b"\n")
    return digest.hexdigest()


def _load_distribution_sources(
    manifest_path: str | Path,
    *,
    verify: bool = True,
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, Any]]:
    path = Path(manifest_path)
    with path.open("r", encoding="utf-8") as handle:
        manifest = json.load(handle)
    if manifest.get("schema_version") != "dvmk.distribution/v1":
        raise ValueError(
            f"Unsupported distribution manifest schema: {manifest.get('schema_version')!r}"
        )
    data = {}
    for source_name, source in manifest.get("sources", {}).items():
        source_path = Path(source["path"])
        if not source_path.is_absolute():
            source_path = path.parent / source_path
        rows = read_jsonl(source_path)
        if verify:
            expected_count = int(source.get("record_count", len(rows)))
            if len(rows) != expected_count:
                raise ValueError(
                    f"Distribution source '{source_name}' record count mismatch: "
                    f"expected {expected_count}, got {len(rows)}"
                )
            expected_hash = source.get("sha256")
            actual_hash = _canonical_records_sha256(rows)
            if expected_hash and actual_hash != expected_hash:
                raise ValueError(
                    f"Distribution source '{source_name}' SHA-256 mismatch: "
                    f"expected {expected_hash}, got {actual_hash}"
                )
        data[source_name] = rows
    return data, manifest


def _load_data_sources(
    config: Dict[str, Any],
    distribution_manifest_path: str | None = None,
) -> tuple[Dict[str, Any], dict[str, Any] | None]:
    data = {}
    manifest = None
    manifest_path = distribution_manifest_path or config.get("distribution_manifest")
    if manifest_path:
        distributed_data, manifest = _load_distribution_sources(
            manifest_path,
            verify=bool(config.get("verify_distribution", True)),
        )
        data.update(distributed_data)
    # Direct sources can supplement a manifest (for example, an MMD reference
    # set), while a materialized manifest takes precedence for matching names.
    for key, source in config.get("data_sources", {}).items():
        if key in data:
            continue
        path = source["path"] if isinstance(source, dict) else source
        data[key] = read_jsonl(path)
    return data, manifest


def run_evaluation(
    config_path: str,
    output_dir: str | None = None,
    distribution_manifest_path: str | None = None,
) -> Dict[str, Any]:
    import_builtin_metrics()
    config = load_yaml(config_path)
    eval_cfg = config["evaluation"]
    out_dir = ensure_dir(output_dir or eval_cfg.get("output_dir", "outputs/evaluation"))
    data, distribution_manifest = _load_data_sources(eval_cfg, distribution_manifest_path)

    results = []
    vector = {}
    for item in eval_cfg.get("metrics", []):
        metric_name = item["name"]
        params = item.get("params", {})
        metric_cls = get_metric(metric_name)
        metric = metric_cls(**params)
        source_key = item.get("source", metric.modality)
        metric_data = data.get(source_key, [])
        metric_context = dict(eval_cfg.get("context", {}))
        if distribution_manifest is not None:
            metric_context["distribution_manifest"] = distribution_manifest
            metric_context["distribution_source"] = distribution_manifest.get("sources", {}).get(
                source_key, {}
            )
        result = metric.compute(metric_data, metadata=None, context=metric_context)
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
    if distribution_manifest is not None:
        payload["distribution_id"] = distribution_manifest.get("distribution_id")
        payload["distribution_manifest"] = str(
            distribution_manifest_path or eval_cfg["distribution_manifest"]
        )
    write_json(out_dir / "evaluation_vector.json", payload)
    write_json(out_dir / "metric_results.json", results)
    return payload
