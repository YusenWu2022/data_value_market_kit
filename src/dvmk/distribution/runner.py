"""Configuration-driven runner for the data-distribution layer."""

from __future__ import annotations

import hashlib
import json
import random
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from dvmk.core.config import load_yaml
from dvmk.core.io import ensure_dir, write_json, write_jsonl

from .registry import get_distribution, import_builtin_distributions
from .transforms import apply_transforms, split_records


def _source_rng(seed: int, source_id: str) -> random.Random:
    digest = hashlib.sha256(f"{seed}:{source_id}".encode()).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def _file_name(source_name: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", source_name).strip("._")
    if not safe:
        raise ValueError(f"Distribution source name '{source_name}' cannot form a safe file name")
    return f"{safe}.jsonl"


def _records_sha256(records: list[dict[str, Any]]) -> str:
    digest = hashlib.sha256()
    for row in records:
        digest.update(json.dumps(row, ensure_ascii=False, sort_keys=True).encode("utf-8"))
        digest.update(b"\n")
    return digest.hexdigest()


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _strip_internal_fields(row: dict[str, Any]) -> dict[str, Any]:
    """Remove lineage-only fields before materializing a public data source."""
    return {key: value for key, value in row.items() if not str(key).startswith("_dvmk_")}


def _oracle_config(source: dict[str, Any], distribution: dict[str, Any]) -> dict[str, Any]:
    """Resolve source-level oracle settings, with an optional distribution default."""
    value = source.get("oracle", distribution.get("oracle", {}))
    if value is True:
        return {"enabled": True}
    if not value:
        return {"enabled": False}
    if not isinstance(value, dict):
        raise ValueError("Distribution oracle configuration must be a mapping or boolean")
    return dict(value)


def _redact_config(value: Any, key: str = "") -> Any:
    sensitive_markers = ("token", "password", "secret", "api_key", "authorization", "credential")
    if any(marker in key.lower() for marker in sensitive_markers):
        return "<redacted>"
    if isinstance(value, dict):
        return {
            str(item_key): _redact_config(item, str(item_key)) for item_key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact_config(item, key) for item in value]
    if isinstance(value, tuple):
        return [_redact_config(item, key) for item in value]
    if isinstance(value, str) and value.startswith(("http://", "https://")):
        parsed = urlsplit(value)
        host = parsed.hostname or ""
        if parsed.port:
            host = f"{host}:{parsed.port}"
        return urlunsplit((parsed.scheme, host, parsed.path, "", ""))
    return value


def _validate_source(item: dict[str, Any]) -> tuple[str, str]:
    source_id = str(item.get("id", item.get("source", ""))).strip()
    provider_name = str(item.get("provider", "")).strip()
    if not source_id:
        raise ValueError("Every distribution source requires a non-empty 'id'")
    if not provider_name:
        raise ValueError(f"Distribution source '{source_id}' requires a 'provider'")
    return source_id, provider_name


def run_distribution(config_path: str, output_dir: str | None = None) -> dict[str, Any]:
    """Materialize all configured sources and write a portable manifest."""
    import_builtin_distributions()
    config = load_yaml(config_path)
    if "distribution" not in config:
        raise KeyError("Distribution config must contain a top-level 'distribution' mapping")
    distribution_cfg = config["distribution"]
    out_dir = ensure_dir(output_dir or distribution_cfg.get("output_dir", "outputs/distribution"))
    seed = int(distribution_cfg.get("seed", 0))
    source_entries = distribution_cfg.get("sources", [])
    if not source_entries:
        raise ValueError("Distribution config requires at least one source")

    manifest_sources: dict[str, dict[str, Any]] = {}
    data_sources: dict[str, str] = {}
    for item in source_entries:
        source_id, provider_name = _validate_source(item)
        rng = _source_rng(seed, source_id)
        provider_cls = get_distribution(provider_name)
        provider = provider_cls(**item.get("params", {}))
        batch = provider.generate(rng=rng, context=distribution_cfg.get("context", {}))
        oracle_cfg = _oracle_config(item, distribution_cfg)
        transformed, transform_audit, transform_oracle = apply_transforms(
            batch.records,
            item.get("transforms"),
            rng,
            return_oracle=True,
        )
        partitions, split_metadata = split_records(transformed, item.get("split"), rng)
        has_named_splits = bool(item.get("split"))
        explicit_output_names = bool((item.get("split") or {}).get("output_names"))
        for split_name, records in partitions.items():
            if not has_named_splits:
                output_name = source_id
            elif explicit_output_names:
                output_name = str(split_name)
            else:
                output_name = f"{source_id}.{split_name}"
            if output_name in manifest_sources:
                raise ValueError(f"Duplicate materialized distribution source '{output_name}'")
            filename = _file_name(output_name)
            public_records = [_strip_internal_fields(row) for row in records]
            write_jsonl(out_dir / filename, public_records)
            fields = sorted({key for row in public_records for key in row})
            source_manifest = {
                "path": filename,
                "format": "jsonl",
                "record_count": len(public_records),
                "sha256": _records_sha256(public_records),
                "fields": fields,
                "provider": provider_name,
                "source_id": source_id,
                "split": split_name or None,
                "provider_metadata": batch.metadata,
                "provider_params": _redact_config(item.get("params", {})),
                "transform_config": _redact_config(item.get("transforms", [])),
                "transforms": transform_audit,
                "split_config": _redact_config(item.get("split")),
                "split_metadata": split_metadata,
            }
            if oracle_cfg.get("enabled", False):
                group_fields = []
                regime_fields = []
                for transform_item in item.get("transforms", []) or []:
                    transform_type = transform_item.get("type", transform_item.get("name"))
                    if transform_type in {"assign_groups", "group_partition", "supplier_partition"}:
                        group_fields.append(str(transform_item.get("field", "supplier_id")))
                    elif transform_type in {"cross_group_overlap", "group_overlap", "overlap"}:
                        group_fields.append(str(transform_item.get("group_field", "supplier_id")))
                    elif transform_type in {"drift", "concept_drift"}:
                        regime_fields.append(str(transform_item.get("regime_field", "regime")))
                oracle_rows = []
                for row in records:
                    oracle_id = row.get("_dvmk_oracle_id")
                    group = next((row[field] for field in group_fields if field in row), None)
                    regime = next((row[field] for field in regime_fields if field in row), None)
                    oracle_rows.append(
                        {
                            "oracle_id": oracle_id,
                            "parent_oracle_id": row.get("_dvmk_parent_oracle_id"),
                            "group": group if group is not None else row.get("supplier_id", row.get("group_id")),
                            "regime": regime if regime is not None else row.get("_dvmk_regime", row.get("regime")),
                            "missing_fields": [
                                key
                                for key, value in row.items()
                                if value is None and not str(key).startswith("_dvmk_")
                            ],
                        }
                    )
                oracle_payload = {
                    "schema_version": "dvmk.distribution_oracle/v1",
                    "distribution_id": distribution_cfg.get(
                        "id", distribution_cfg.get("name", "distribution")
                    ),
                    "source_id": source_id,
                    "materialized_source": output_name,
                    "seed": seed,
                    "transforms": _redact_config(transform_oracle.get("transforms", [])),
                    "transform_audit": transform_audit,
                    "split": split_name or None,
                    "split_config": _redact_config(item.get("split")),
                    "row_trace": oracle_rows,
                }
                oracle_filename = f"oracle/{_file_name(output_name)[:-6]}.oracle.json"
                write_json(out_dir / oracle_filename, oracle_payload)
                source_manifest.update(
                    {
                        "oracle_artifact": oracle_filename,
                        "oracle_schema_version": oracle_payload["schema_version"],
                        "oracle_config": _redact_config(oracle_cfg),
                        "oracle_record_count": len(oracle_rows),
                        "oracle_sha256": _file_sha256(out_dir / oracle_filename),
                    }
                )
            manifest_sources[output_name] = source_manifest
            data_sources[output_name] = filename

    payload = {
        "schema_version": "dvmk.distribution/v1",
        "distribution_id": distribution_cfg.get("id", distribution_cfg.get("name", "distribution")),
        "distribution_name": distribution_cfg.get("name", "distribution"),
        "seed": seed,
        "config_sha256": hashlib.sha256(Path(config_path).read_bytes()).hexdigest(),
        "sources": manifest_sources,
        "data_sources": data_sources,
    }
    write_json(out_dir / "distribution_manifest.json", payload)
    return payload
