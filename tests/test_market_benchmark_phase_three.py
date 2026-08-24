import hashlib
import json
from pathlib import Path

import pytest

from dvmk.benchmark.metrics import measure_outcome
from dvmk.benchmark.runner import run_benchmark
from dvmk.pricing.base import Bid, PricingResult


def _read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines()]


def test_phase_three_example_runs_full_matrix_and_hashes_artifacts(tmp_path):
    payload = run_benchmark(
        "configs/benchmark/phase_three_market_benchmark.yaml",
        output_dir=str(tmp_path),
    )

    assert payload["schema_version"] == "dvmk.market_benchmark/v1"
    assert payload["run_count"] == 4 * 2 * 3 * 2
    assert payload["sequence_count"] == 4 * 2 * 2
    assert payload["distribution_id"] == "phase_two_distribution_research"
    assert payload["dimensions"]["rounds"] == ["launch", "mature", "stale"]
    for artifact in payload["artifacts"].values():
        path = tmp_path / artifact["path"]
        assert path.is_file()
        assert artifact["record_count"] == len(_read_jsonl(path))
        assert artifact["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()

    runs = _read_jsonl(tmp_path / "benchmark_runs.jsonl")
    assert all(row["schema_version"] == "dvmk.market_benchmark_run/v1" for row in runs)
    assert all(row["properties"]["capacity_feasible"] for row in runs)
    assert all(row["properties"]["demand_feasible"] for row in runs)
    assert all(row["properties"]["true_value_coverage"] for row in runs)

    truthful = next(
        row
        for row in runs
        if row["mechanism_id"] == "posted_price"
        and row["bid_policy_id"] == "truthful"
        and row["round_id"] == "launch"
        and row["repetition"] == 0
    )
    shaded = next(
        row
        for row in runs
        if row["mechanism_id"] == "posted_price"
        and row["bid_policy_id"] == "shaded_80"
        and row["round_id"] == "launch"
        and row["repetition"] == 0
    )
    assert truthful["metrics"]["true_welfare"] == pytest.approx(210)
    assert truthful["metrics"]["reported_welfare"] == pytest.approx(210)
    assert shaded["metrics"]["true_welfare"] == pytest.approx(210)
    assert shaded["metrics"]["reported_welfare"] == pytest.approx(168)


def test_long_horizon_state_and_discounted_aggregates_are_preserved(tmp_path):
    run_benchmark(
        "configs/benchmark/phase_three_market_benchmark.yaml",
        output_dir=str(tmp_path),
    )
    runs = [
        row
        for row in _read_jsonl(tmp_path / "benchmark_runs.jsonl")
        if row["mechanism_id"] == "learning_posted_price"
        and row["bid_policy_id"] == "truthful"
        and row["repetition"] == 0
    ]
    assert [row["round_id"] for row in runs] == ["launch", "mature", "stale"]
    trials = [
        sum(arm["trials"] for arm in row["diagnostics"]["bandit_state"].values())
        for row in runs
    ]
    assert trials == sorted(trials)
    assert trials[0] < trials[-1]

    sequence = next(
        row
        for row in _read_jsonl(tmp_path / "benchmark_sequences.jsonl")
        if row["mechanism_id"] == "learning_posted_price"
        and row["bid_policy_id"] == "truthful"
        and row["repetition"] == 0
    )
    expected = sum(
        (0.95**index) * row["metrics"]["true_welfare"] for index, row in enumerate(runs)
    )
    assert sequence["metrics"]["discounted_true_welfare"] == pytest.approx(expected)
    assert sequence["num_rounds"] == 3


def test_outcome_checks_detect_violations_and_do_not_invent_missing_values():
    result = PricingResult(
        mechanism="test.invalid",
        allocation={"buyer": ["p", "p"], "unknown": ["p"]},
        payments={"buyer": 25.0, "unknown": 1.0},
        seller_revenue={"p": 26.0},
        welfare=999.0,
        diagnostics={"seller_payments": {"seller": 30.0}},
    )
    metrics, properties, details = measure_outcome(
        result,
        values={"buyer": {"p": 10.0}},
        bids=[Bid("buyer", "p", 8.0)],
        supply={"p": 1},
        demand={"buyer": 1, "unknown": 1},
    )

    assert metrics["true_welfare"] == pytest.approx(20)
    assert metrics["true_value_coverage_rate"] == pytest.approx(2 / 3)
    assert metrics["reported_bid_coverage_rate"] == pytest.approx(2 / 3)
    assert properties["capacity_feasible"] is False
    assert properties["demand_feasible"] is False
    assert properties["true_value_coverage"] is False
    assert properties["buyer_individual_rationality"] is None
    assert properties["weak_budget_balance"] is False
    assert details["capacity_violations"] == {"p": 2}


def test_benchmark_rejects_invalid_rounds_and_missing_state_handoff(tmp_path):
    values = tmp_path / "values.json"
    values.write_text(
        json.dumps(
            {
                "schema_version": "dvmk.valuation/v2",
                "values": [
                    {
                        "user_id": "buyer",
                        "task_id": "task",
                        "product_id": "p",
                        "value": 10,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    config = tmp_path / "benchmark.yaml"
    config.write_text(
        """
benchmark:
  values: values.json
  mechanisms:
    - id: posted
      name: pricing.posted_price
      params: {default_price: 1}
      state_handoff: [missing_state]
  rounds:
    - {id: first}
    - {id: second}
""".strip()
        + "\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="state_handoff path 'missing_state'"):
        run_benchmark(str(config), output_dir=str(tmp_path / "missing-state"))

    config.write_text(
        """
benchmark:
  values: values.json
  mechanisms:
    - {id: posted, name: pricing.posted_price}
  rounds:
    - {id: invalid, value_multiplier: -1}
""".strip()
        + "\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="value_multiplier must be"):
        run_benchmark(str(config), output_dir=str(tmp_path / "negative"))


def test_benchmark_seeds_and_economic_results_are_reproducible(tmp_path):
    first_dir = tmp_path / "first"
    second_dir = tmp_path / "second"
    run_benchmark(
        "configs/benchmark/phase_three_market_benchmark.yaml", output_dir=str(first_dir)
    )
    run_benchmark(
        "configs/benchmark/phase_three_market_benchmark.yaml", output_dir=str(second_dir)
    )
    first = _read_jsonl(first_dir / "benchmark_runs.jsonl")
    second = _read_jsonl(second_dir / "benchmark_runs.jsonl")
    assert [row["seed"] for row in first] == [row["seed"] for row in second]
    assert [row["allocation"] for row in first] == [row["allocation"] for row in second]
    assert [row["payments"] for row in first] == [row["payments"] for row in second]
    comparable = [
        {key: value for key, value in row["metrics"].items() if key != "runtime_seconds"}
        for row in first
    ]
    expected = [
        {key: value for key, value in row["metrics"].items() if key != "runtime_seconds"}
        for row in second
    ]
    assert comparable == expected


def test_multiple_valuation_instances_remain_separate_benchmark_dimensions(tmp_path):
    values = tmp_path / "values.json"
    values.write_text(
        json.dumps(
            {
                "schema_version": "dvmk.valuation/v2",
                "distribution_id": "distribution_a",
                "values": [
                    {
                        "user_id": "buyer",
                        "task_id": "task",
                        "product_id": "p",
                        "value": 10,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    config = tmp_path / "benchmark.yaml"
    config.write_text(
        """
benchmark:
  instances:
    - {id: high_value, values: values.json}
    - {id: low_value, values: values.json, value_multiplier: 0.5}
  supply: {p: 1}
  mechanisms:
    - {id: posted, name: pricing.posted_price, params: {default_price: 1}}
""".strip()
        + "\n",
        encoding="utf-8",
    )
    payload = run_benchmark(str(config), output_dir=str(tmp_path / "out"))
    assert payload["dimensions"]["instances"] == ["high_value", "low_value"]
    assert payload["run_count"] == 2
    assert payload["distribution_ids"] == {
        "high_value": "distribution_a",
        "low_value": "distribution_a",
    }
    assert {row["instance_id"] for row in payload["run_aggregates"]} == {
        "high_value",
        "low_value",
    }
    rows = {row["instance_id"]: row for row in _read_jsonl(tmp_path / "out/benchmark_runs.jsonl")}
    assert rows["high_value"]["metrics"]["true_welfare"] == pytest.approx(10)
    assert rows["low_value"]["metrics"]["true_welfare"] == pytest.approx(5)

    with pytest.raises(ValueError, match="--values can only override"):
        run_benchmark(
            str(config), values_path=str(values), output_dir=str(tmp_path / "invalid-override")
        )


def test_rounds_support_arrivals_and_bid_policy_overrides(tmp_path):
    values = tmp_path / "values.json"
    values.write_text(
        json.dumps(
            {
                "schema_version": "dvmk.valuation/v2",
                "values": [
                    {"user_id": "a", "task_id": "t", "product_id": "p", "value": 10},
                    {"user_id": "b", "task_id": "t", "product_id": "p", "value": 8},
                ],
            }
        ),
        encoding="utf-8",
    )
    config = tmp_path / "benchmark.yaml"
    config.write_text(
        """
benchmark:
  values: values.json
  supply: {p: 2}
  market_context: {api_token: do-not-store}
  bid_policies:
    - {id: shaded, mode: shaded, shading: 0.8}
  rounds:
    - {id: all_buyers}
    - id: one_buyer
      active_buyers: [a]
      active_products: [p]
      bid_policy: {shading: 0.5}
  mechanisms:
    - {id: first, name: pricing.first_price_auction}
""".strip()
        + "\n",
        encoding="utf-8",
    )
    payload = run_benchmark(str(config), output_dir=str(tmp_path / "out"))
    rows = _read_jsonl(tmp_path / "out/benchmark_runs.jsonl")
    assert rows[0]["metrics"]["num_bids"] == 2
    assert rows[0]["metrics"]["reported_welfare"] == pytest.approx(14.4)
    assert rows[1]["metrics"]["num_bids"] == 1
    assert rows[1]["metrics"]["reported_welfare"] == pytest.approx(5)
    assert rows[0]["conditions"]["market_context"]["api_token"] == "<redacted>"
    assert payload["config"]["market_context"]["api_token"] == "<redacted>"
