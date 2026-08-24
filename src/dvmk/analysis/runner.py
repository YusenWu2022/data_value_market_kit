"""Analyze benchmark artifacts into audited comparisons and leaderboards."""

from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any

from dvmk.benchmark.runner import _redact_config, _stable_seed
from dvmk.core.config import load_yaml
from dvmk.core.io import ensure_dir, write_json, write_jsonl
from dvmk.core.run_metadata import add_input_artifact, file_sha256, finish_run, start_run

from .statistics import bootstrap_mean_interval

ANALYSIS_SCHEMA_VERSION = "dvmk.market_analysis/v1"
LEADERBOARD_SCHEMA_VERSION = "dvmk.market_leaderboard_row/v1"
COMPARISON_SCHEMA_VERSION = "dvmk.market_comparison/v1"
LINEAGE_SCHEMA_VERSION = "dvmk.experiment_lineage/v1"
SUPPORTED_BENCHMARK_SCHEMAS = {"dvmk.market_benchmark/v1"}


def _safe_artifact(root: Path, metadata: dict[str, Any]) -> tuple[Path, list[dict[str, Any]]]:
    relative = metadata.get("path")
    if not relative:
        raise ValueError("Benchmark artifact metadata requires a path")
    root = root.resolve()
    path = (root / str(relative)).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"Benchmark artifact escapes its directory: {relative!r}")
    if not path.is_file():
        raise FileNotFoundError(f"Benchmark artifact not found: {path}")
    actual_hash = file_sha256(path)
    if metadata.get("sha256") and actual_hash != metadata["sha256"]:
        raise ValueError(f"Benchmark artifact SHA-256 mismatch: {relative}")
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    if metadata.get("record_count") is not None and len(rows) != int(metadata["record_count"]):
        raise ValueError(f"Benchmark artifact record count mismatch: {relative}")
    return path, rows


def _group_key(row: dict[str, Any], fields: list[str]) -> tuple[str, ...]:
    return tuple(str(row.get(field)) for field in fields)


def _metric(row: dict[str, Any], name: str) -> float:
    value = row.get("metrics", {}).get(name)
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
        raise ValueError(f"Metric {name!r} is missing or non-finite in a benchmark row")
    return float(value)


def _leaderboard(
    rows: list[dict[str, Any]],
    config: dict[str, Any],
    *,
    seed: int,
    confidence: float,
    samples: int,
) -> list[dict[str, Any]]:
    identifier = str(config.get("id", "leaderboard"))
    metric = str(config.get("metric", "true_welfare"))
    direction = str(config.get("direction", "maximize"))
    if direction not in {"maximize", "minimize"}:
        raise ValueError("Leaderboard direction must be maximize or minimize")
    group_by = [str(value) for value in config.get(
        "group_by", ["instance_id", "mechanism_id", "bid_policy_id"]
    )]
    required = [str(value) for value in config.get("require_properties", [])]
    exclude_failed = bool(config.get("exclude_failed", True))
    tie_tolerance = float(config.get("tie_tolerance", 1e-12))
    if not math.isfinite(tie_tolerance) or tie_tolerance < 0:
        raise ValueError("Leaderboard tie_tolerance must be finite and non-negative")
    grouped: dict[tuple[str, ...], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[_group_key(row, group_by)].append(row)
    output = []
    for key, group in sorted(grouped.items()):
        eligible = [
            row for row in group if all(row.get("properties", {}).get(name) is True for name in required)
        ]
        selected = eligible if exclude_failed else group
        constraint_failures = len(group) - len(eligible)
        entry = {
            "schema_version": LEADERBOARD_SCHEMA_VERSION,
            "leaderboard_id": identifier,
            "metric": metric,
            "direction": direction,
            "group": dict(zip(group_by, key)),
            "observations_total": len(group),
            "constraint_failures": constraint_failures,
            "required_properties": required,
        }
        if selected:
            values = [_metric(row, metric) for row in selected]
            entry.update(
                bootstrap_mean_interval(
                    values,
                    confidence=confidence,
                    samples=samples,
                    seed=_stable_seed(seed, identifier, *key),
                )
            )
            entry["status"] = "eligible"
        else:
            entry.update(
                {
                    "mean": None,
                    "std": None,
                    "ci_lower": None,
                    "ci_upper": None,
                    "confidence": confidence,
                    "observations": 0,
                    "bootstrap_samples": samples,
                }
            )
            entry["status"] = "ineligible"
        output.append(entry)
    eligible_entries = [entry for entry in output if entry["status"] == "eligible"]
    eligible_entries.sort(
        key=lambda entry: (
            -entry["mean"] if direction == "maximize" else entry["mean"],
            tuple(entry["group"].values()),
        )
    )
    previous_score = None
    previous_rank = None
    for position, entry in enumerate(eligible_entries, start=1):
        if previous_score is not None and abs(entry["mean"] - previous_score) <= tie_tolerance:
            entry["rank"] = previous_rank
        else:
            entry["rank"] = position
            previous_rank = position
        previous_score = entry["mean"]
    for entry in output:
        if entry["status"] != "eligible":
            entry["rank"] = None
    return output


def _paired_comparisons(
    rows: list[dict[str, Any]],
    config: dict[str, Any],
    *,
    seed: int,
    confidence: float,
    samples: int,
) -> list[dict[str, Any]]:
    identifier = str(config.get("id", "comparison"))
    metric = str(config.get("metric", "true_welfare"))
    direction = str(config.get("direction", "maximize"))
    if direction not in {"maximize", "minimize"}:
        raise ValueError("Comparison direction must be maximize or minimize")
    compare_field = str(config.get("compare_field", "mechanism_id"))
    baseline = str(config.get("baseline", ""))
    if not baseline:
        raise ValueError(f"Comparison {identifier!r} requires a baseline")
    group_by = [str(value) for value in config.get("group_by", ["instance_id", "bid_policy_id"])]
    paired_by = [str(value) for value in config.get("paired_by", ["round_id", "repetition"])]
    if not paired_by:
        raise ValueError("Comparison paired_by must contain at least one field")
    grouped: dict[tuple[str, ...], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[_group_key(row, group_by)].append(row)
    output = []
    for group_key, group in sorted(grouped.items()):
        by_candidate: dict[str, dict[tuple[str, ...], dict[str, Any]]] = defaultdict(dict)
        for row in group:
            candidate = str(row.get(compare_field))
            pair_key = _group_key(row, paired_by)
            if pair_key in by_candidate[candidate]:
                raise ValueError(
                    f"Duplicate paired comparison key for {candidate!r}: {pair_key}"
                )
            by_candidate[candidate][pair_key] = row
        if baseline not in by_candidate:
            raise ValueError(
                f"Comparison baseline {baseline!r} is missing for group {group_key}"
            )
        baseline_rows = by_candidate[baseline]
        for candidate, candidate_rows in sorted(by_candidate.items()):
            if candidate == baseline:
                continue
            common = sorted(set(baseline_rows) & set(candidate_rows))
            if not common:
                continue
            differences = [
                _metric(candidate_rows[key], metric) - _metric(baseline_rows[key], metric)
                for key in common
            ]
            interval = bootstrap_mean_interval(
                differences,
                confidence=confidence,
                samples=samples,
                seed=_stable_seed(seed, identifier, *group_key, candidate),
            )
            output.append(
                {
                    "schema_version": COMPARISON_SCHEMA_VERSION,
                    "comparison_id": identifier,
                    "metric": metric,
                    "direction": direction,
                    "compare_field": compare_field,
                    "baseline": baseline,
                    "candidate": candidate,
                    "group": dict(zip(group_by, group_key)),
                    "paired_by": paired_by,
                    "pairs": len(common),
                    "candidate_wins": sum(
                        value > 0 if direction == "maximize" else value < 0
                        for value in differences
                    ),
                    "ties": sum(abs(value) <= 1e-12 for value in differences),
                    "candidate_losses": sum(
                        value < 0 if direction == "maximize" else value > 0
                        for value in differences
                    ),
                    "mean_difference": interval.pop("mean"),
                    **interval,
                }
            )
    return output


def run_analysis(
    config_path: str,
    benchmark_path: str | None = None,
    output_dir: str | None = None,
) -> dict[str, Any]:
    """Verify and statistically analyze a market benchmark artifact."""

    loaded = load_yaml(config_path)
    if not isinstance(loaded, dict) or "analysis" not in loaded:
        raise KeyError("Analysis config must contain a top-level 'analysis' mapping")
    config = loaded["analysis"]
    if not isinstance(config, dict):
        raise TypeError("Top-level analysis configuration must be a mapping")
    resolved = benchmark_path or config.get("benchmark")
    if not resolved:
        raise ValueError("Analysis requires a market benchmark artifact")
    benchmark_file = Path(resolved)
    if not benchmark_file.is_absolute() and not benchmark_path:
        benchmark_file = Path(config_path).parent / benchmark_file
    if not benchmark_file.is_file():
        raise FileNotFoundError(f"Benchmark summary not found: {benchmark_file}")
    seed = int(config.get("seed", 0))
    confidence = float(config.get("confidence", 0.95))
    samples = int(config.get("bootstrap_samples", 1000))
    metadata = start_run("market_analysis", config_path, seed=seed)
    add_input_artifact(metadata, benchmark_file, role="market_benchmark")
    benchmark = json.loads(benchmark_file.read_text(encoding="utf-8"))
    if benchmark.get("schema_version") not in SUPPORTED_BENCHMARK_SCHEMAS:
        raise ValueError(f"Unsupported benchmark schema: {benchmark.get('schema_version')!r}")
    artifacts = benchmark.get("artifacts", {})
    run_path, run_rows = _safe_artifact(benchmark_file.parent, artifacts.get("runs", {}))
    sequence_path, sequence_rows = _safe_artifact(
        benchmark_file.parent, artifacts.get("sequences", {})
    )
    add_input_artifact(metadata, run_path, role="benchmark_runs")
    add_input_artifact(metadata, sequence_path, role="benchmark_sequences")

    # Validate once even when every leaderboard happens to have one observation.
    bootstrap_mean_interval([0.0], confidence=confidence, samples=samples, seed=seed)
    leaderboard_cfgs = config.get("leaderboards") or [
        {
            "id": "run_true_welfare",
            "artifact": "runs",
            "metric": "true_welfare",
            "direction": "maximize",
            "require_properties": [
                "capacity_feasible",
                "demand_feasible",
                "nonnegative_payments",
                "true_value_coverage",
            ],
        }
    ]
    if not isinstance(leaderboard_cfgs, list) or not leaderboard_cfgs:
        raise ValueError("analysis.leaderboards must be a non-empty list")
    leaderboard_rows = []
    leaderboard_ids = set()
    for item in leaderboard_cfgs:
        if not isinstance(item, dict):
            raise TypeError("Each leaderboard configuration must be a mapping")
        identifier = str(item.get("id", "leaderboard"))
        if not identifier or identifier in leaderboard_ids:
            raise ValueError(f"Leaderboard IDs must be non-empty and unique: {identifier!r}")
        leaderboard_ids.add(identifier)
        artifact_name = str(item.get("artifact", "runs"))
        if artifact_name not in {"runs", "sequences"}:
            raise ValueError("Leaderboard artifact must be runs or sequences")
        source = sequence_rows if artifact_name == "sequences" else run_rows
        leaderboard_rows.extend(
            _leaderboard(source, item, seed=seed, confidence=confidence, samples=samples)
        )

    comparison_rows = []
    comparison_ids = set()
    for item in config.get("comparisons", []) or []:
        if not isinstance(item, dict):
            raise TypeError("Each comparison configuration must be a mapping")
        identifier = str(item.get("id", "comparison"))
        if not identifier or identifier in comparison_ids:
            raise ValueError(f"Comparison IDs must be non-empty and unique: {identifier!r}")
        comparison_ids.add(identifier)
        artifact_name = str(item.get("artifact", "runs"))
        if artifact_name not in {"runs", "sequences"}:
            raise ValueError("Comparison artifact must be runs or sequences")
        source = sequence_rows if artifact_name == "sequences" else run_rows
        comparison_rows.extend(
            _paired_comparisons(source, item, seed=seed, confidence=confidence, samples=samples)
        )

    max_witnesses = max(0, int(config.get("max_failure_witnesses", 100)))
    witnesses = []
    if max_witnesses:
        for row in run_rows:
            failed = sorted(
                name for name, value in row.get("properties", {}).items() if value is False
            )
            if failed:
                witnesses.append(
                    {
                        "instance_id": row.get("instance_id"),
                        "mechanism_id": row.get("mechanism_id"),
                        "bid_policy_id": row.get("bid_policy_id"),
                        "round_id": row.get("round_id"),
                        "repetition": row.get("repetition"),
                        "failed_properties": failed,
                        "property_details": row.get("property_details", {}),
                    }
                )
                if len(witnesses) >= max_witnesses:
                    break

    out_dir = ensure_dir(output_dir or config.get("output_dir", "outputs/analysis"))
    write_jsonl(out_dir / "leaderboard.jsonl", leaderboard_rows)
    write_jsonl(out_dir / "comparisons.jsonl", comparison_rows)
    write_jsonl(out_dir / "failure_witnesses.jsonl", witnesses)
    lineage = {
        "schema_version": LINEAGE_SCHEMA_VERSION,
        "analysis_id": str(config.get("id", "market_analysis")),
        "benchmark": {
            "path": str(benchmark_file),
            "sha256": file_sha256(benchmark_file),
            "schema_version": benchmark["schema_version"],
            "benchmark_id": benchmark.get("benchmark_id"),
        },
        "benchmark_artifacts": benchmark.get("artifacts"),
        "valuation_inputs": benchmark.get("run_metadata", {}).get("input_artifacts", []),
        "valuation_schema_versions": benchmark.get("valuation_schema_versions", {}),
        "distribution_ids": benchmark.get("distribution_ids", {}),
        "analysis_config_sha256": metadata["config_sha256"],
    }
    write_json(out_dir / "lineage.json", lineage)
    payload = {
        "schema_version": ANALYSIS_SCHEMA_VERSION,
        "analysis_id": str(config.get("id", "market_analysis")),
        "benchmark_id": benchmark.get("benchmark_id"),
        "confidence": confidence,
        "bootstrap_samples": samples,
        "leaderboard_rows": len(leaderboard_rows),
        "comparison_rows": len(comparison_rows),
        "failure_witnesses": len(witnesses),
        "config": _redact_config(config),
        "artifacts": {
            "leaderboard": {
                "path": "leaderboard.jsonl",
                "record_count": len(leaderboard_rows),
                "sha256": file_sha256(out_dir / "leaderboard.jsonl"),
            },
            "comparisons": {
                "path": "comparisons.jsonl",
                "record_count": len(comparison_rows),
                "sha256": file_sha256(out_dir / "comparisons.jsonl"),
            },
            "failure_witnesses": {
                "path": "failure_witnesses.jsonl",
                "record_count": len(witnesses),
                "sha256": file_sha256(out_dir / "failure_witnesses.jsonl"),
            },
            "lineage": {
                "path": "lineage.json",
                "sha256": file_sha256(out_dir / "lineage.json"),
            },
        },
        "run_metadata": finish_run(metadata),
    }
    write_json(out_dir / "market_analysis.json", payload)
    return payload
