"""Dataset-shift constructors inspired by common robustness benchmarks."""

from __future__ import annotations

import math
import random
from collections import Counter, defaultdict
from typing import Any, Callable

_ORACLE_ID = "_dvmk_oracle_id"
_PARENT_ORACLE_ID = "_dvmk_parent_oracle_id"
_REGIME = "_dvmk_regime"


def _copy_rows(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [dict(row) for row in records]


def _ensure_unique_oracle_ids(records: list[dict[str, Any]]) -> None:
    """Give resampled rows stable unique lineage IDs while retaining ancestry."""
    seen: dict[str, int] = {}
    for row in records:
        oracle_id = row.get(_ORACLE_ID)
        if oracle_id is None:
            continue
        base_id = str(oracle_id)
        occurrence = seen.get(base_id, 0)
        seen[base_id] = occurrence + 1
        if occurrence:
            row[_PARENT_ORACLE_ID] = base_id
            row[_ORACLE_ID] = f"{base_id}::resample::{occurrence}"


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
    # Internal lineage fields are never data fields and must not be masked.
    fields = [field for field in fields if not str(field).startswith("_dvmk_")]
    per_field = cfg.get("per_field", {})
    value = cfg.get("value")
    for probability in [default_probability, *map(float, per_field.values())]:
        if not 0 <= probability <= 1:
            raise ValueError("Missingness probabilities must be in [0, 1]")
    mechanism = str(cfg.get("mechanism", "mcar")).lower()
    if mechanism not in {"mcar", "mar", "mnar"}:
        raise ValueError("Missingness mechanism must be 'mcar', 'mar', or 'mnar'")
    condition_field = cfg.get("condition_field")
    if mechanism == "mar" and not condition_field:
        raise ValueError("MAR missingness requires 'condition_field'")
    if mechanism == "mnar" and not cfg.get("target_field"):
        raise ValueError("MNAR missingness requires 'target_field'")
    output = _copy_rows(records)

    def probability_for(row: dict[str, Any], field: str) -> float:
        probability = float(per_field.get(field, default_probability))
        if mechanism == "mcar":
            return probability
        if mechanism == "mar":
            condition = row.get(condition_field)
            values = cfg.get("condition_values")
            if values is not None:
                active = condition in values
            else:
                threshold = cfg.get("condition_threshold")
                active = (
                    float(condition) >= float(threshold)
                    if threshold is not None and condition is not None
                    else bool(condition)
                )
            multiplier = float(cfg.get("active_multiplier", 2.0)) if active else 1.0
            return min(1.0, max(0.0, probability * multiplier))
        target = row.get(cfg["target_field"])
        if target is None:
            return probability
        if isinstance(target, (int, float)) and not isinstance(target, bool):
            direction = str(cfg.get("direction", "high")).lower()
            if direction not in {"high", "low"}:
                raise ValueError("MNAR direction must be 'high' or 'low'")
            factor = float(cfg.get("value_sensitivity", 1.0))
            signal = max(-1.0, min(1.0, float(target)))
            if direction == "low":
                signal = -signal
            return min(1.0, max(0.0, probability * math.exp(factor * signal)))
        missing_values = cfg.get("missing_values", [])
        return min(1.0, max(0.0, probability * (2.0 if target in missing_values else 0.5)))

    for row in output:
        for field in fields:
            probability = probability_for(row, field)
            if field in row and rng.random() < probability:
                row[field] = value
    return output


def _assign_groups(
    records: list[dict[str, Any]], cfg: dict[str, Any], rng: random.Random
) -> list[dict[str, Any]]:
    field = str(cfg.get("field", "supplier_id"))
    values = [str(value) for value in cfg.get("values", [])]
    num_groups = int(cfg.get("num_groups", len(values) or 0))
    if not values:
        if num_groups <= 0:
            raise ValueError("assign_groups requires non-empty 'values' or positive 'num_groups'")
        prefix = str(cfg.get("prefix", "group"))
        values = [f"{prefix}_{index}" for index in range(num_groups)]
    if len(set(values)) != len(values):
        raise ValueError("assign_groups values must be unique")
    method = str(cfg.get("method", "iid")).lower()
    probabilities = cfg.get("probabilities", cfg.get("weights"))
    if probabilities is not None:
        if len(probabilities) != len(values) or any(float(value) < 0 for value in probabilities):
            raise ValueError("assign_groups probabilities must match values and be non-negative")
        total = sum(float(value) for value in probabilities)
        if total <= 0:
            raise ValueError("assign_groups probabilities must have positive sum")
        probabilities = [float(value) / total for value in probabilities]
    elif method in {"iid", "random"}:
        probabilities = [1.0 / len(values)] * len(values)
    elif method in {"dirichlet", "label_skew", "non_iid"}:
        concentration = float(cfg.get("concentration", 1.0))
        if concentration <= 0:
            raise ValueError("assign_groups concentration must be positive")
        label_field = cfg.get("stratify_field", cfg.get("label_field"))
        if not label_field:
            probabilities = [
                rng.gammavariate(concentration, 1.0) for _ in values
            ]
            total = sum(probabilities)
            probabilities = [value / total for value in probabilities]
        else:
            grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
            output = _copy_rows(records)
            for row in output:
                grouped[str(row.get(label_field))].append(row)
            for rows in grouped.values():
                weights = [rng.gammavariate(concentration, 1.0) for _ in values]
                total = sum(weights)
                local = [weight / total for weight in weights]
                for row in rows:
                    row[field] = rng.choices(values, weights=local, k=1)[0]
            return output
    else:
        raise ValueError("assign_groups method must be iid, dirichlet, label_skew, or non_iid")
    output = _copy_rows(records)
    for row in output:
        row[field] = rng.choices(values, weights=probabilities, k=1)[0]
    return output


def _cross_group_overlap(
    records: list[dict[str, Any]], cfg: dict[str, Any], rng: random.Random
) -> list[dict[str, Any]]:
    group_field = str(cfg.get("group_field", "supplier_id"))
    rate = float(cfg.get("overlap_rate", cfg.get("fraction", 0.0)))
    if not 0 <= rate <= 1:
        raise ValueError("cross_group_overlap overlap_rate must be in [0, 1]")
    groups = list(dict.fromkeys(str(row.get(group_field)) for row in records))
    if len(groups) < 2 or rate == 0:
        return _copy_rows(records)
    source_groups = [str(item) for item in cfg.get("source_groups", groups)]
    target_groups = [str(item) for item in cfg.get("target_groups", groups)]
    id_field = cfg.get("id_field")
    candidates = [
        row for row in records if str(row.get(group_field)) in source_groups
    ]
    copies = max(0, round(len(candidates) * rate))
    selected = rng.sample(candidates, min(copies, len(candidates)))
    output = _copy_rows(records)
    for row in selected:
        source_group = str(row.get(group_field))
        targets = [group for group in target_groups if group != source_group]
        if not targets:
            continue
        target = rng.choice(targets)
        duplicate = dict(row)
        duplicate[group_field] = target
        duplicate[_PARENT_ORACLE_ID] = row.get(_ORACLE_ID)
        if duplicate.get(_ORACLE_ID) is not None:
            duplicate[_ORACLE_ID] = f"{duplicate[_ORACLE_ID]}::overlap::{target}"
        if id_field and duplicate.get(id_field) is not None:
            duplicate[id_field] = f"{duplicate[id_field]}::overlap::{target}"
        output.append(duplicate)
    return output


def _near_duplicate(
    records: list[dict[str, Any]], cfg: dict[str, Any], rng: random.Random
) -> list[dict[str, Any]]:
    """Create controlled near-copies for redundancy and deduplication studies."""
    rate = float(cfg.get("rate", cfg.get("fraction", cfg.get("overlap_rate", 0.0))))
    if not 0 <= rate <= 1:
        raise ValueError("near_duplicate rate must be in [0, 1]")
    if not records or rate == 0:
        return _copy_rows(records)
    copies = round(len(records) * rate)
    selected = rng.sample(records, min(copies, len(records)))
    id_field = cfg.get("id_field")
    fields = list(cfg.get("numeric_fields", cfg.get("fields", [])))
    std = float(cfg.get("std", cfg.get("noise_std", 0.0)))
    if std < 0:
        raise ValueError("near_duplicate std must be non-negative")
    output = _copy_rows(records)
    for index, source in enumerate(selected):
        duplicate = dict(source)
        duplicate[_PARENT_ORACLE_ID] = source.get(_ORACLE_ID)
        if duplicate.get(_ORACLE_ID) is not None:
            duplicate[_ORACLE_ID] = f"{duplicate[_ORACLE_ID]}::near_duplicate::{index}"
        if id_field and duplicate.get(id_field) is not None:
            duplicate[id_field] = f"{duplicate[id_field]}::near_duplicate::{index}"
        for field in fields:
            value = duplicate.get(field)
            if isinstance(value, (int, float)) and not isinstance(value, bool) and std:
                duplicate[field] = float(value) + rng.gauss(0.0, std)
        for field, value in cfg.get("replacements", {}).items():
            if field in duplicate:
                duplicate[field] = value
        output.append(duplicate)
    return output


def _long_tail(
    records: list[dict[str, Any]], cfg: dict[str, Any], rng: random.Random
) -> list[dict[str, Any]]:
    field = str(cfg.get("field", "label"))
    exponent = float(cfg.get("exponent", cfg.get("alpha", 1.0)))
    if exponent <= 0:
        raise ValueError("long_tail exponent must be positive")
    categories = list(cfg.get("values", []))
    if not categories:
        categories = list(dict.fromkeys(row.get(field) for row in records))
    if not categories:
        return []
    size = int(cfg.get("size", len(records)))
    if size < 0:
        raise ValueError("long_tail size must be non-negative")
    if size == 0:
        return []
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in records:
        value = row.get(field)
        grouped[(type(value).__name__, repr(value))].append(row)
    weights = [1.0 / ((index + 1) ** exponent) for index in range(len(categories))]
    keys = [(type(category).__name__, repr(category)) for category in categories]
    if any(not grouped.get(key) for key in keys):
        missing = [category for category, key in zip(categories, keys) if not grouped.get(key)]
        raise ValueError(f"long_tail categories have no source records: {missing}")
    output = []
    for index in range(size):
        category_index = rng.choices(range(len(categories)), weights=weights, k=1)[0]
        category = categories[category_index]
        row = dict(rng.choice(grouped[keys[category_index]]))
        row[field] = category
        if _ORACLE_ID in row:
            row[_PARENT_ORACLE_ID] = row[_ORACLE_ID]
            row[_ORACLE_ID] = f"{row[_ORACLE_ID]}::longtail::{index}"
        output.append(row)
    return output


def _drift(
    records: list[dict[str, Any]], cfg: dict[str, Any], rng: random.Random
) -> list[dict[str, Any]]:
    field = str(cfg.get("field", "time"))
    regime_field = str(cfg.get("regime_field", "regime"))
    regimes = cfg.get("regimes")
    if not isinstance(regimes, list) or not regimes:
        raise ValueError("drift requires a non-empty regimes list")
    mode = str(cfg.get("mode", "gradual")).lower()
    if mode not in {"gradual", "abrupt", "recurring"}:
        raise ValueError("drift mode must be gradual, abrupt, or recurring")
    def time_key(item: tuple[int, dict[str, Any]]) -> tuple[int, Any, int]:
        index, row = item
        value = row.get(field)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return 0, float(value), index
        if value is not None:
            return 1, str(value), index
        return 2, "", index

    ordered = sorted(enumerate(records), key=time_key)
    output = _copy_rows(records)
    total = len(records)
    period = max(1, int(cfg.get("period", len(regimes))))
    for position, (original_index, _) in enumerate(ordered):
        if mode == "abrupt":
            index = min(len(regimes) - 1, int(position * len(regimes) / max(total, 1)))
        elif mode == "recurring":
            index = (position // period) % len(regimes)
        else:
            progress = position / max(total - 1, 1)
            index = min(len(regimes) - 1, int(progress * (len(regimes) - 1)))
        output[original_index][regime_field] = regimes[index]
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
    *,
    return_oracle: bool = False,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]] | tuple[
    list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]
]:
    """Apply ordered transforms and return records plus an audit trail."""
    output = _copy_rows(records)
    if return_oracle:
        seen_ids: dict[str, int] = {}
        for index, row in enumerate(output):
            if _ORACLE_ID in row:
                raise ValueError(f"Reserved internal field {_ORACLE_ID!r} already exists")
            base_id = str(row.get("record_id", row.get("id", index)))
            occurrence = seen_ids.get(base_id, 0)
            seen_ids[base_id] = occurrence + 1
            row[_ORACLE_ID] = base_id if occurrence == 0 else f"{base_id}::{occurrence}"
    audit = []
    oracle_transforms = []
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
        elif transform in {"assign_groups", "group_partition", "supplier_partition"}:
            output = _assign_groups(output, item, rng)
        elif transform in {"cross_group_overlap", "group_overlap", "overlap"}:
            output = _cross_group_overlap(output, item, rng)
        elif transform in {"near_duplicate", "near_duplicates"}:
            output = _near_duplicate(output, item, rng)
        elif transform in {"exact_overlap", "redundancy"}:
            output = _near_duplicate(output, item, rng)
        elif transform in {"long_tail", "longtail"}:
            output = _long_tail(output, item, rng)
        elif transform in {"drift", "concept_drift"}:
            output = _drift(output, item, rng)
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
            original = _copy_rows(output)
            duplicated = []
            for copy_index in range(copies):
                for row in original:
                    duplicate = dict(row)
                    if _ORACLE_ID in duplicate:
                        duplicate[_PARENT_ORACLE_ID] = duplicate[_ORACLE_ID]
                        duplicate[_ORACLE_ID] = f"{duplicate[_ORACLE_ID]}::duplicate::{copy_index}"
                    duplicated.append(duplicate)
            output = original + duplicated
        else:
            raise ValueError(f"Unsupported distribution transform '{transform}'")
        if return_oracle:
            _ensure_unique_oracle_ids(output)
        audit_entry = {"type": transform, "input_count": before, "output_count": len(output)}
        if transform == "missingness":
            audit_entry["mechanism"] = str(item.get("mechanism", "mcar")).lower()
        oracle_transforms.append({
            **audit_entry,
            "config": {
                key: value
                for key, value in item.items()
                if key not in {"api_token", "password", "secret"}
            },
        })
        audit.append(audit_entry)
    if not return_oracle:
        return [
            {
                key: value
                for key, value in row.items()
                if key not in {_ORACLE_ID, _PARENT_ORACLE_ID}
            }
            for row in output
        ], audit
    group_fields = []
    regime_fields = []
    for item in transforms or []:
        transform = item.get("type", item.get("name"))
        if transform in {"assign_groups", "group_partition", "supplier_partition"}:
            group_fields.append(str(item.get("field", "supplier_id")))
        elif transform in {"cross_group_overlap", "group_overlap", "overlap"}:
            group_fields.append(str(item.get("group_field", "supplier_id")))
        elif transform in {"drift", "concept_drift"}:
            regime_fields.append(str(item.get("regime_field", "regime")))

    def first_present(row: dict[str, Any], fields: list[str], fallback: Any) -> Any:
        for field in fields:
            if field in row:
                return row[field]
        return fallback

    oracle = {
        "schema_version": "dvmk.distribution_oracle/v1",
        "transforms": oracle_transforms,
        "row_trace": [
            {
                "oracle_id": row.get(_ORACLE_ID),
                "parent_oracle_id": row.get(_PARENT_ORACLE_ID),
                "group": first_present(
                    row, group_fields, row.get("supplier_id", row.get("group_id"))
                ),
                "regime": first_present(row, regime_fields, row.get(_REGIME, row.get("regime"))),
                "missing_fields": [
                    key
                    for key, value in row.items()
                    if value is None and not str(key).startswith("_dvmk_")
                ],
            }
            for row in output
        ],
    }
    return output, audit, oracle


def summarize_field(records: list[dict[str, Any]], field: str) -> dict[str, int]:
    """Small utility useful to tests and downstream diagnostics."""
    return {str(key): value for key, value in Counter(row.get(field) for row in records).items()}
