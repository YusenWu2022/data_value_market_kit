from __future__ import annotations

import csv
import json
from copy import deepcopy
from pathlib import Path
from typing import Any, Iterable

from dvmk.core.config import load_yaml

_KINDS = {
    "user": "users",
    "buyer": "users",
    "task": "tasks",
    "preference": "preferences",
    "pairwise": "preferences",
    "rating": "preferences",
    "rights": "rights_bundle",
    "rights_bundle": "rights_bundle",
    "cost": "cost_context",
    "cost_context": "cost_context",
}


def _parse_cell(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    value = value.strip()
    if value == "":
        return None
    if value[0] in "[{\"" or value in {"true", "false", "null"}:
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            pass
    try:
        return float(value) if any(ch in value.lower() for ch in (".", "e")) else int(value)
    except ValueError:
        return value


def _unflatten(row: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for dotted_key, raw_value in row.items():
        if raw_value is None or raw_value == "":
            continue
        target = out
        parts = str(dotted_key).split(".")
        leaf = parts[-1]
        if isinstance(raw_value, str) and (
            leaf.endswith("_id") or leaf in {"record_type", "entity_type", "kind"}
        ):
            value = raw_value.strip()
        else:
            value = _parse_cell(raw_value)
        for part in parts[:-1]:
            target = target.setdefault(part, {})
        target[parts[-1]] = value
    return out


def _read_payload(path: Path, file_format: str | None) -> Any:
    fmt = (file_format or path.suffix.lstrip(".")).lower()
    if fmt == "json":
        with path.open("r", encoding="utf-8") as stream:
            return json.load(stream)
    if fmt in {"yaml", "yml"}:
        return load_yaml(str(path))
    if fmt in {"jsonl", "ndjson"}:
        rows = []
        with path.open("r", encoding="utf-8") as stream:
            for line_number, line in enumerate(stream, start=1):
                if not line.strip():
                    continue
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError as exc:
                    raise ValueError(f"Invalid JSON on {path}:{line_number}: {exc.msg}") from exc
        return rows
    if fmt in {"csv", "tsv"}:
        delimiter = "\t" if fmt == "tsv" else ","
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            return [dict(row) for row in csv.DictReader(stream, delimiter=delimiter)]
    raise ValueError(
        f"Unsupported requirements format '{fmt}' for {path}. "
        "Supported formats: JSON, YAML, JSONL/NDJSON, CSV, TSV."
    )


def _empty_bundle() -> dict[str, Any]:
    return {
        "users": [],
        "tasks": [],
        "preferences": [],
        "rights_bundle": {},
        "cost_context": {},
        "metadata": {},
    }


def _record_kind(record: dict[str, Any]) -> str | None:
    explicit = record.get("record_type", record.get("entity_type", record.get("kind")))
    if explicit is not None:
        return _KINDS.get(str(explicit).lower())
    preference_keys = {
        "rating",
        "score",
        "choice",
        "preferred",
        "rejected",
        "left",
        "right",
        "preferred_metrics",
        "rejected_metrics",
    }
    if preference_keys.intersection(record):
        return "preferences"
    if "task_id" in record and "user_id" not in record:
        return "tasks"
    if "user_id" in record and "task_id" not in record:
        return "users"
    return None


def _strip_kind(record: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in record.items()
        if key not in {"record_type", "entity_type", "kind"}
    }


def _add_record(bundle: dict[str, Any], record: dict[str, Any]) -> None:
    kind = _record_kind(record)
    clean = _strip_kind(record)
    if kind in {"users", "tasks", "preferences"}:
        bundle[kind].append(clean)
        return
    if kind in {"rights_bundle", "cost_context"}:
        bundle[kind].update(clean)
        return

    # A wide tabular row can define a user and an assigned task together.
    if "user_id" in clean and "task_id" in clean:
        user_fields = clean.get("user", {}) or {}
        task_fields = clean.get("task", {}) or {}
        user = {"user_id": clean["user_id"], **user_fields}
        task = {"task_id": clean["task_id"], "user_id": clean["user_id"], **task_fields}
        for key, value in clean.items():
            if key.startswith("user_") and key != "user_id":
                user[key.removeprefix("user_")] = value
            elif key.startswith("task_") and key != "task_id":
                task[key.removeprefix("task_")] = value
        bundle["users"].append(user)
        bundle["tasks"].append(task)
        return
    raise ValueError(
        "Cannot classify requirement record. Add record_type=user|task|preference|rights|cost; "
        f"record keys were {sorted(clean)}."
    )


def _normalize_payload(payload: Any) -> dict[str, Any]:
    bundle = _empty_bundle()
    if payload is None:
        return bundle
    if isinstance(payload, list):
        for record in payload:
            if not isinstance(record, dict):
                raise ValueError("Every requirements list/JSONL item must be an object")
            if set(record).intersection({"users", "tasks", "preferences", "requirements"}):
                bundle = merge_requirement_bundles(bundle, _normalize_payload(record))
            else:
                _add_record(bundle, record)
        return bundle
    if not isinstance(payload, dict):
        raise ValueError("Requirements input must be an object or a list of objects")

    if "requirements" in payload and isinstance(payload["requirements"], (dict, list)):
        payload = payload["requirements"]
        if isinstance(payload, list):
            return _normalize_payload(payload)

    canonical = {"users", "tasks", "preferences", "rights_bundle", "cost_context", "metadata"}
    if canonical.intersection(payload):
        for key in ("users", "tasks", "preferences"):
            rows = payload.get(key, []) or []
            if isinstance(rows, dict):
                rows = [rows]
            if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
                raise ValueError(f"requirements.{key} must be an object or list of objects")
            bundle[key].extend(deepcopy(rows))
        for key in ("rights_bundle", "cost_context", "metadata"):
            value = payload.get(key, {}) or {}
            if not isinstance(value, dict):
                raise ValueError(f"requirements.{key} must be an object")
            bundle[key].update(deepcopy(value))
        return bundle

    _add_record(bundle, payload)
    return bundle


def _rename_columns(payload: Any, mapping: dict[str, str]) -> Any:
    if not mapping:
        return payload
    if isinstance(payload, list):
        return [_rename_columns(item, mapping) for item in payload]
    if not isinstance(payload, dict):
        return payload
    return _unflatten({mapping.get(key, key): value for key, value in payload.items()})


def load_requirements(
    path: str | Path,
    *,
    file_format: str | None = None,
    column_mapping: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Load and normalize buyer/task/preference requirements from a portable file."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Requirements file does not exist: {path}")
    fmt = (file_format or path.suffix.lstrip(".")).lower()
    payload = _read_payload(path, file_format)
    if fmt in {"csv", "tsv"}:
        mapping = column_mapping or {}
        payload = [
            _unflatten({mapping.get(key, key): value for key, value in row.items()})
            for row in payload
        ]
    else:
        payload = _rename_columns(payload, column_mapping or {})
    bundle = _normalize_payload(payload)
    bundle["metadata"].setdefault("sources", []).append(str(path))
    return bundle


def _deep_merge(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    merged = deepcopy(left)
    for key, value in right.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = deepcopy(value)
    return merged


def _deduplicate(rows: Iterable[dict[str, Any]], identity: str) -> list[dict[str, Any]]:
    ordered: list[dict[str, Any]] = []
    positions: dict[str, int] = {}
    for row in rows:
        if identity not in row:
            ordered.append(deepcopy(row))
            continue
        row_id = str(row[identity])
        if row_id in positions:
            index = positions[row_id]
            ordered[index] = _deep_merge(ordered[index], row)
        else:
            positions[row_id] = len(ordered)
            ordered.append(deepcopy(row))
    return ordered


def merge_requirement_bundles(*bundles: dict[str, Any]) -> dict[str, Any]:
    merged = _empty_bundle()
    for bundle in bundles:
        merged["users"].extend(bundle.get("users", []) or [])
        merged["tasks"].extend(bundle.get("tasks", []) or [])
        merged["preferences"].extend(bundle.get("preferences", []) or [])
        for key in ("rights_bundle", "cost_context"):
            merged[key] = _deep_merge(merged[key], bundle.get(key, {}) or {})
        metadata = bundle.get("metadata", {}) or {}
        sources = metadata.get("sources", []) or []
        merged["metadata"] = _deep_merge(
            merged["metadata"], {key: value for key, value in metadata.items() if key != "sources"}
        )
        merged["metadata"].setdefault("sources", []).extend(sources)
    merged["users"] = _deduplicate(merged["users"], "user_id")
    merged["tasks"] = _deduplicate(merged["tasks"], "task_id")
    return merged


def collect_requirements(
    valuation_config: dict[str, Any],
    config_path: str | Path,
    extra_paths: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Resolve configured sources relative to YAML and merge them with inline contexts.

    Sources are merged in order. Inline YAML is applied last, so an experiment can
    override an imported profile without editing the source system's export.
    """
    base_dir = Path(config_path).resolve().parent
    configured_specs = valuation_config.get("requirements", []) or []
    if isinstance(configured_specs, (str, dict)):
        configured_specs = [configured_specs]
    source_specs = [(spec, base_dir) for spec in configured_specs]
    source_specs.extend((path, Path.cwd()) for path in (extra_paths or []))

    bundles = []
    for spec, relative_to in source_specs:
        if isinstance(spec, str):
            spec = {"path": spec}
        if not isinstance(spec, dict) or not spec.get("path"):
            raise ValueError("Each valuation.requirements source needs a path")
        path = Path(str(spec["path"]))
        if not path.is_absolute():
            path = relative_to / path
        bundles.append(
            load_requirements(
                path,
                file_format=spec.get("format"),
                column_mapping=spec.get("column_mapping"),
            )
        )

    inline = {
        "users": valuation_config.get("users", []) or [],
        "tasks": valuation_config.get("tasks", []) or [],
        "preferences": valuation_config.get("preferences", []) or [],
        "rights_bundle": valuation_config.get("rights_bundle", {}) or {},
        "cost_context": valuation_config.get("cost_context", {}) or {},
        "metadata": {"inline_config": str(Path(config_path).resolve())},
    }
    return merge_requirement_bundles(*bundles, inline)
