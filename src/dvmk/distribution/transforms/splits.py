"""IID, stratified, domain/group, temporal, and predefined split constructors."""

from __future__ import annotations

import math
import random
from collections import defaultdict
from typing import Any


def _normalized_ratios(config: dict[str, Any]) -> tuple[list[str], list[float]]:
    ratios = config.get("ratios", {"train": 0.8, "test": 0.2})
    names = list(ratios)
    values = [float(ratios[name]) for name in names]
    if not names or any(value < 0 for value in values) or sum(values) <= 0:
        raise ValueError("Split ratios must be non-negative with a positive sum")
    total = sum(values)
    return names, [value / total for value in values]


def _counts(total: int, ratios: list[float]) -> list[int]:
    exact = [total * ratio for ratio in ratios]
    result = [math.floor(value) for value in exact]
    order = sorted(range(len(result)), key=lambda index: exact[index] - result[index], reverse=True)
    for index in order[: total - sum(result)]:
        result[index] += 1
    return result


def _partition_sequence(
    records: list[dict[str, Any]], names: list[str], ratios: list[float]
) -> dict[str, list[dict[str, Any]]]:
    counts = _counts(len(records), ratios)
    output = {}
    offset = 0
    for name, count in zip(names, counts):
        output[name] = [dict(row) for row in records[offset : offset + count]]
        offset += count
    return output


def _stratified(
    records: list[dict[str, Any]],
    names: list[str],
    ratios: list[float],
    field: str,
    rng: random.Random,
) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in records:
        grouped[str(row.get(field))].append(row)
    output = {name: [] for name in names}
    for rows in grouped.values():
        rng.shuffle(rows)
        partition = _partition_sequence(rows, names, ratios)
        for name in names:
            output[name].extend(partition[name])
    for rows in output.values():
        rng.shuffle(rows)
    return output


def _grouped(
    records: list[dict[str, Any]],
    names: list[str],
    ratios: list[float],
    field: str,
    rng: random.Random,
) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in records:
        grouped[str(row.get(field))].append(row)
    groups = list(grouped.values())
    rng.shuffle(groups)
    output = {name: [] for name in names}
    desired = [len(records) * ratio for ratio in ratios]
    for group in sorted(groups, key=len, reverse=True):
        split_index = min(
            range(len(names)),
            key=lambda index: (len(output[names[index]]) + len(group)) / max(desired[index], 1e-12),
        )
        output[names[split_index]].extend(dict(row) for row in group)
    return output


def _predefined(
    records: list[dict[str, Any]], config: dict[str, Any]
) -> dict[str, list[dict[str, Any]]]:
    field = config.get("field", "split")
    mapping = {str(key): str(value) for key, value in config.get("mapping", {}).items()}
    drop_field = bool(config.get("drop_field", False))
    output: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for original in records:
        row = dict(original)
        raw_name = str(row.get(field))
        name = mapping.get(raw_name, raw_name)
        if raw_name == "None" and "default" in config:
            name = str(config["default"])
        if drop_field:
            row.pop(field, None)
        output[name].append(row)
    return dict(output)


def _views(
    records: list[dict[str, Any]], config: dict[str, Any]
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, Any]]:
    views = config.get("views")
    if not isinstance(views, dict) or not views:
        raise ValueError("views split requires a non-empty mapping of view names to field lists")
    id_fields = list(config.get("id_fields", ["record_id", "id"]))
    output = {}
    metadata = {}
    for view_name, spec in views.items():
        if isinstance(spec, dict):
            fields = list(spec.get("fields", []))
        else:
            fields = list(spec)
        if not fields:
            raise ValueError(f"View {view_name!r} must select at least one field")
        rows = []
        for row in records:
            view = {field: row[field] for field in fields if field in row}
            for id_field in id_fields:
                if id_field in row:
                    view[id_field] = row[id_field]
            # Preserve private lineage until the runner emits the separate
            # oracle artifact. These keys are stripped from public JSONL.
            for field, value in row.items():
                if str(field).startswith("_dvmk_"):
                    view[field] = value
            view[str(config.get("view_field", "view_id"))] = str(view_name)
            rows.append(view)
        output[str(view_name)] = rows
        metadata[str(view_name)] = {"fields": fields, "record_count": len(rows)}
    return output, metadata


def split_records(
    records: list[dict[str, Any]],
    config: dict[str, Any] | None,
    rng: random.Random,
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, Any]]:
    """Construct named distributions while keeping groups or time order when requested."""
    if not config:
        return {"": [dict(row) for row in records]}, {"method": "none"}
    method = config.get("method", "random")
    if method in {"views", "complementary", "complementary_views"}:
        output, view_metadata = _views(records, config)
        output_names = config.get("output_names", {})
        renamed = {output_names.get(name, name): rows for name, rows in output.items()}
        return renamed, {
            "method": method,
            "field": config.get("field"),
            "counts": {name: len(rows) for name, rows in renamed.items()},
            "views": view_metadata,
        }
    if method == "predefined":
        output = _predefined(records, config)
    else:
        names, ratios = _normalized_ratios(config)
        if method in {"random", "iid"}:
            shuffled = [dict(row) for row in records]
            rng.shuffle(shuffled)
            output = _partition_sequence(shuffled, names, ratios)
        elif method == "stratified":
            output = _stratified(records, names, ratios, config["field"], rng)
        elif method in {"group", "domain"}:
            output = _grouped(records, names, ratios, config["field"], rng)
        elif method in {"temporal", "time", "stream"}:
            field = config["field"]

            def time_key(row: dict[str, Any]) -> tuple[int, Any]:
                value = row.get(field)
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    return 0, float(value)
                if value is not None:
                    return 1, str(value)
                return 2, ""

            ordered = sorted(records, key=time_key)
            output = _partition_sequence(ordered, names, ratios)
        else:
            raise ValueError(f"Unsupported split method '{method}'")
    output_names = config.get("output_names", {})
    renamed = {output_names.get(name, name): rows for name, rows in output.items()}
    metadata = {
        "method": method,
        "field": config.get("field"),
        "counts": {name: len(rows) for name, rows in renamed.items()},
    }
    return renamed, metadata
