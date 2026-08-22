import hashlib
import json
from pathlib import Path
from typing import Any, Dict

from dvmk.core.config import load_yaml
from dvmk.core.io import ensure_dir, read_jsonl, write_json
from dvmk.core.run_metadata import add_input_artifact, finish_run, start_run

from .artifacts import MetricArtifactWriter, validate_score_artifacts
from .base import METRIC_LEVELS, MetricResult
from .registry import get_metric, import_builtin_metrics
from .task_utility.cache import CachedTaskUtility, FileTaskUtilityCache
from .task_utility.registry import build_task_utility

EVALUATION_SCHEMA_VERSION = "dvmk.evaluation/v2"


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
    seed = int(eval_cfg.get("seed", 0))
    run_metadata = start_run("evaluation", config_path, seed=seed)
    data, distribution_manifest = _load_data_sources(eval_cfg, distribution_manifest_path)
    manifest_path = distribution_manifest_path or eval_cfg.get("distribution_manifest")
    if manifest_path:
        add_input_artifact(run_metadata, manifest_path, role="distribution_manifest")
    for source_name, source in eval_cfg.get("data_sources", {}).items():
        source_path = source.get("path") if isinstance(source, dict) else source
        if source_path and Path(source_path).is_file():
            add_input_artifact(run_metadata, source_path, role=f"data_source:{source_name}")

    cache_cfg = eval_cfg.get("task_utility_cache", {}) or {}
    cache_enabled = bool(cache_cfg.get("enabled", True))
    cache_root = cache_cfg.get("path", out_dir / "cache" / "task_utility")
    task_cache = FileTaskUtilityCache(cache_root) if cache_enabled else None

    results = []
    vector = {}
    warnings = []
    for metric_index, item in enumerate(eval_cfg.get("metrics", [])):
        metric_name = item["name"]
        params = item.get("params", {})
        metric_cls = get_metric(metric_name)
        metric = metric_cls(**params)
        source_key = item.get("source", metric.modality)
        metric_data = data.get(source_key, [])
        metric_context = dict(eval_cfg.get("context", {}))
        metric_seed = int.from_bytes(
            hashlib.sha256(f"{seed}:{metric_index}:{metric_name}".encode("utf-8")).digest()[:8],
            "big",
        )
        metric_context.update(
            {
                "seed": metric_seed,
                "source_name": source_key,
                "artifact_writer": MetricArtifactWriter(out_dir, metric_name),
            }
        )
        if distribution_manifest is not None:
            metric_context["distribution_manifest"] = distribution_manifest
            metric_context["distribution_source"] = distribution_manifest.get("sources", {}).get(
                source_key, {}
            )
        task_utility_spec = item.get("task_utility")
        if task_utility_spec is not None:
            utility, normalized_spec = build_task_utility(task_utility_spec)
            if task_cache is not None and bool(task_utility_spec.get("cache", True)):
                utility = CachedTaskUtility(utility, normalized_spec, task_cache)
            metric_context["task_utility"] = utility
            evaluation_source = task_utility_spec.get("evaluation_source")
            if evaluation_source is not None:
                if evaluation_source not in data:
                    raise KeyError(
                        f"Metric {metric_name!r} task_utility evaluation_source "
                        f"{evaluation_source!r} is unavailable"
                    )
                metric_context["task_utility_evaluation_data"] = data[evaluation_source]
        result = metric.compute(metric_data, metadata=None, context=metric_context)
        if not isinstance(result, MetricResult):
            raise TypeError(
                f"Metric {metric_name!r} returned {type(result).__name__}; expected MetricResult"
            )
        validate_score_artifacts(result, out_dir)
        results.append(result.to_dict())
        vector[result.name] = result.value
        alias = item.get("alias")
        if alias:
            vector[alias] = result.value
        if result.level not in METRIC_LEVELS:
            warnings.append(
                f"Metric {metric_name} uses non-standard level {result.level!r}; "
                f"recommended levels are {sorted(METRIC_LEVELS)}."
            )
        if result.details.get("status") == "skipped":
            warnings.append(
                f"Metric {metric_name} was skipped: {result.details.get('reason', 'no reason given')}"
            )
        result_warnings = result.details.get("warnings", [])
        if isinstance(result_warnings, str):
            result_warnings = [result_warnings]
        warnings.extend(f"Metric {metric_name}: {warning}" for warning in result_warnings)

    product_id = eval_cfg.get("product_id", "product")
    payload = {
        "schema_version": EVALUATION_SCHEMA_VERSION,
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
    if task_cache is not None:
        payload["task_utility_cache"] = task_cache.diagnostics()
    payload["run_metadata"] = finish_run(run_metadata, warnings=warnings)
    write_json(out_dir / "evaluation_vector.json", payload)
    write_json(out_dir / "metric_results.json", results)
    return payload
