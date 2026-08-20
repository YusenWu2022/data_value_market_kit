"""Dataset-shift constructors inspired by common robustness benchmarks."""

from __future__ import annotations

import math
import random
from collections import Counter, defaultdict
from typing import Any, Callable


def _copy_rows(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [dict(row) for row in records]


def _compare(actual: Any, operator: str, expected: Any) -> bool:
    operations: dict[str, Callable[[Any, Any], bool]] = {
        "eq": lambda left, right: left == right,
        "ne": lambda left, right: left != right,
        "gt": lambda left, right: left > right,
        "ge": lambda left, right: left >= right,
        "lt": lambda left, right: left < right,
        "le": lambda left, right: left <= right,
        "in": lambda left, right: left in right,
        "not_in": lambda left, right: left not in right,
        "contains": lambda left, right: right in left,
    }
    if operator not in operations:
        raise ValueError(f"Unsupported filter operator '{operator}'")
    try:
        return operations[operator](actual, expected)
    except (TypeError, KeyError):
        return False


def _filter(records: list[dict[str, Any]], cfg: dict[str, Any]) -> list[dict[str, Any]]:
    field = cfg["field"]
    operator = cfg.get("operator", "eq")
    expected = cfg.get("value")
    return [row for row in records if _compare(row.get(field), operator, expected)]


def _sample(
    records: list[dict[str, Any]], cfg: dict[str, Any], rng: random.Random
) -> list[dict[str, Any]]:
    if not records:
        return []
    size = cfg.get("size")
    if size is None:
        size = round(len(records) * float(cfg.get("fraction", 1.0)))
    size = int(size)
    if size < 0:
        raise ValueError("Sample size must be non-negative")
    replace = bool(cfg.get("replace", False))
    weight_field = cfg.get("weight_field")
    if weight_field is not None:
        weights = [max(0.0, float(row.get(weight_field, 0.0))) for row in records]
        if not any(weights):
            raise ValueError(f"All sampling weights in field '{weight_field}' are zero")
        if not replace and size > len(records):
            raise ValueError("Cannot sample more records than available without replacement")
        if not replace and size > sum(weight > 0 for weight in weights):
            raise ValueError("Not enough positive-weight records to sample without replacement")
        if replace:
            return _copy_rows(rng.choices(records, weights=weights, k=size))
        pool = list(records)
        pool_weights = list(weights)
        selected = []
        for _ in range(size):
            choice = rng.choices(range(len(pool)), weights=pool_weights, k=1)[0]
            selected.append(dict(pool.pop(choice)))
            pool_weights.pop(choice)
        return selected
    if replace:
        return _copy_rows(rng.choices(records, k=size))
    if size > len(records):
        raise ValueError("Cannot sample more records than available without replacement")
    return _copy_rows(rng.sample(records, size))


def _largest_remainder_counts(total: int, probabilities: list[float]) -> list[int]:
    exact = [total * probability for probability in probabilities]
    counts = [math.floor(value) for value in exact]
    order = sorted(range(len(exact)), key=lambda index: exact[index] - counts[index], reverse=True)
    for index in order[: total - sum(counts)]:
        counts[index] += 1
    return counts


def _label_shift(
    records: list[dict[str, Any]], cfg: dict[str, Any], rng: random.Random
) -> list[dict[str, Any]]:
    field = cfg.get("label_field", cfg.get("field", "label"))
    proportions = cfg["proportions"]
    labels = list(proportions)
    probabilities = [float(proportions[label]) for label in labels]
    if any(value < 0 for value in probabilities) or sum(probabilities) <= 0:
        raise ValueError("Label-shift proportions must be non-negative with a positive sum")
    total_probability = sum(probabilities)
    probabilities = [value / total_probability for value in probabilities]
    size = int(cfg.get("size", len(records)))
    counts = _largest_remainder_counts(size, probabilities)
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in records:
        grouped[str(row.get(field))].append(row)
    selected = []
    replace = bool(cfg.get("replace", True))
    for label, count in zip(labels, counts):
        candidates = grouped.get(str(label), [])
        if count and not candidates:
            raise ValueError(f"No records exist for requested label '{label}' in field '{field}'")
        if not replace and count > len(candidates):
            raise ValueError(f"Not enough records for label '{label}' without replacement")
        chosen = rng.choices(candidates, k=count) if replace else rng.sample(candidates, count)
        selected.extend(_copy_rows(chosen))
    rng.shuffle(selected)
    return selected


def _covariate_shift(
    records: list[dict[str, Any]], cfg: dict[str, Any], rng: random.Random
) -> list[dict[str, Any]]:
    field = cfg["field"]
    numeric = [float(row[field]) for row in records if row.get(field) is not None]
    if not numeric:
        raise ValueError(f"Covariate-shift field '{field}' has no numeric values")
    mean = sum(numeric) / len(numeric)
    variance = sum((value - mean) ** 2 for value in numeric) / len(numeric)
    scale = math.sqrt(variance) or 1.0
    direction = cfg.get("direction", "high")
    sign = 1.0 if direction == "high" else -1.0
    if direction not in {"high", "low"}:
        raise ValueError("Covariate-shift direction must be 'high' or 'low'")
    strength = float(cfg.get("strength", 1.0))
    weights = []
    for row in records:
        value = row.get(field)
        z_score = 0.0 if value is None else (float(value) - mean) / scale
        weights.append(math.exp(max(-20.0, min(20.0, sign * strength * z_score))))
    size = int(cfg.get("size", len(records)))
    return _copy_rows(rng.choices(records, weights=weights, k=size))


def _missingness(
    records: list[dict[str, Any]], cfg: dict[str, Any], rng: random.Random
) -> list[dict[str, Any]]:
    default_probability = float(cfg.get("probability", 0.1))
    fields = cfg.get("fields") or sorted({key for row in records for key in row})
    per_field = cfg.get("per_field", {})
    value = cfg.get("value")
    for probability in [default_probability, *map(float, per_field.values())]:
        if not 0 <= probability <= 1:
            raise ValueError("Missingness probabilities must be in [0, 1]")
    output = _copy_rows(records)
    for row in output:
        for field in fields:
            probability = float(per_field.get(field, default_probability))
            if field in row and rng.random() < probability:
                row[field] = value
    return output


def _numeric_noise(
    records: list[dict[str, Any]], cfg: dict[str, Any], rng: random.Random
) -> list[dict[str, Any]]:
    fields = cfg["fields"]
    std = float(cfg.get("std", 1.0))
    mean = float(cfg.get("mean", 0.0))
    clip = cfg.get("clip")
    output = _copy_rows(records)
    for row in output:
        for field in fields:
            value = row.get(field)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                shifted = float(value) + rng.gauss(mean, std)
                if clip is not None:
                    shifted = max(float(clip[0]), min(float(clip[1]), shifted))
                row[field] = shifted
    return output


def _label_noise(
    records: list[dict[str, Any]], cfg: dict[str, Any], rng: random.Random
) -> list[dict[str, Any]]:
    field = cfg.get("label_field", cfg.get("field", "label"))
    probability = float(cfg.get("probability", 0.1))
    if not 0 <= probability <= 1:
        raise ValueError("Label-noise probability must be in [0, 1]")
    labels = cfg.get("labels") or list(dict.fromkeys(row.get(field) for row in records))
    output = _copy_rows(records)
    for row in output:
        alternatives = [label for label in labels if label != row.get(field)]
        if alternatives and rng.random() < probability:
            row[field] = rng.choice(alternatives)
    return output


def apply_transforms(
    records: list[dict[str, Any]],
    transforms: list[dict[str, Any]] | None,
    rng: random.Random,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Apply ordered transforms and return records plus an audit trail."""
    output = _copy_rows(records)
    audit = []
    for item in transforms or []:
        transform = item.get("type", item.get("name"))
        before = len(output)
        if transform == "filter":
            output = _filter(output, item)
        elif transform in {"sample", "bootstrap"}:
            config = dict(item)
            if transform == "bootstrap":
                config.setdefault("replace", True)
            output = _sample(output, config, rng)
        elif transform == "label_shift":
            output = _label_shift(output, item, rng)
        elif transform == "covariate_shift":
            output = _covariate_shift(output, item, rng)
        elif transform == "missingness":
            output = _missingness(output, item, rng)
        elif transform in {"numeric_noise", "measurement_noise"}:
            output = _numeric_noise(output, item, rng)
        elif transform in {"label_noise", "concept_shift"}:
            output = _label_noise(output, item, rng)
        elif transform == "shuffle":
            output = _copy_rows(output)
            rng.shuffle(output)
        elif transform == "duplicate":
            copies = int(item.get("copies", 1))
            if copies < 0:
                raise ValueError("Duplicate copies must be non-negative")
            output = _copy_rows(output) + [dict(row) for _ in range(copies) for row in output]
        else:
            raise ValueError(f"Unsupported distribution transform '{transform}'")
        audit.append({"type": transform, "input_count": before, "output_count": len(output)})
    return output, audit


def summarize_field(records: list[dict[str, Any]], field: str) -> dict[str, int]:
    """Small utility useful to tests and downstream diagnostics."""
    return {str(key): value for key, value in Counter(row.get(field) for row in records).items()}
