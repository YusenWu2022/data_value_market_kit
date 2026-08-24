import hashlib
import json
from pathlib import Path

import pytest

from dvmk.analysis.runner import run_analysis
from dvmk.analysis.statistics import bootstrap_mean_interval
from dvmk.benchmark.runner import run_benchmark
from dvmk.simulation.base import BaseBidStrategy, StrategyDecision
from dvmk.simulation.registry import register_strategy
from dvmk.simulation.runner import run_simulation


def _read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines()]


def _values(path, rows):
    path.write_text(
        json.dumps({"schema_version": "dvmk.valuation/v2", "values": rows}),
        encoding="utf-8",
    )


def test_phase_four_example_emits_audited_stateful_trace(tmp_path):
    payload = run_simulation(
        "configs/simulation/phase_four_strategy_simulation.yaml", output_dir=str(tmp_path)
    )
    trace_path = tmp_path / payload["artifacts"]["trace"]["path"]
    trace = _read_jsonl(trace_path)

    assert payload["schema_version"] == "dvmk.market_simulation/v1"
    assert payload["num_rounds"] == 6
    assert len(trace) == 6
    assert payload["artifacts"]["trace"]["sha256"] == hashlib.sha256(
        trace_path.read_bytes()
    ).hexdigest()
    assert trace[0]["schema_version"] == "dvmk.market_simulation_round/v1"
    assert trace[0]["strategy_states"]["buyer_a"] != trace[-1]["strategy_states"]["buyer_a"]
    assert payload["participant_totals"]["buyer_a"]["utility"] >= 0
    assert all(row["properties"]["capacity_feasible"] for row in trace)


def test_strategy_decisions_and_economic_outcomes_are_seed_reproducible(tmp_path):
    first_dir = tmp_path / "first"
    second_dir = tmp_path / "second"
    run_simulation(
        "configs/simulation/phase_four_strategy_simulation.yaml", output_dir=str(first_dir)
    )
    run_simulation(
        "configs/simulation/phase_four_strategy_simulation.yaml", output_dir=str(second_dir)
    )
    first = _read_jsonl(first_dir / "simulation_trace.jsonl")
    second = _read_jsonl(second_dir / "simulation_trace.jsonl")
    for rows in (first, second):
        for row in rows:
            row["metrics"].pop("runtime_seconds")
    assert first == second


def test_adaptive_shading_responds_to_acceptance_without_hidden_state(tmp_path):
    values = tmp_path / "values.json"
    _values(
        values,
        [{"user_id": "buyer", "task_id": "task", "product_id": "p", "value": 100}],
    )
    config = tmp_path / "simulation.yaml"
    config.write_text(
        """
simulation:
  values: values.json
  mechanism:
    name: pricing.posted_price
    params: {posted_prices: {p: 60}}
  participants:
    - buyer_id: buyer
      strategy:
        name: strategy.adaptive_shading
        params: {initial_shading: 0.5, step: 0.2, min_shading: 0.1, max_shading: 1.0}
  rounds: [{id: r0}, {id: r1}, {id: r2}]
""".strip()
        + "\n",
        encoding="utf-8",
    )
    run_simulation(str(config), output_dir=str(tmp_path / "out"))
    trace = _read_jsonl(tmp_path / "out/simulation_trace.jsonl")
    assert [row["decisions"][0]["bid_value"] for row in trace] == [50, 70, 50]
    assert [row["observations"]["buyer"]["p"]["accepted"] for row in trace] == [
        False,
        True,
        False,
    ]
    assert trace[0]["strategy_states"]["buyer"]["p"]["shading"] == pytest.approx(0.7)
    assert trace[1]["strategy_states"]["buyer"]["p"]["shading"] == pytest.approx(0.5)


def test_simulation_hands_mechanism_state_to_the_next_round(tmp_path):
    values = tmp_path / "values.json"
    _values(
        values,
        [{"user_id": "buyer", "task_id": "task", "product_id": "p", "value": 20}],
    )
    config = tmp_path / "simulation.yaml"
    config.write_text(
        """
simulation:
  values: values.json
  mechanism:
    name: pricing.contextual_bandit_posted_price
    params: {price_grid: [5, 10], min_trials_per_arm: 1}
  state_handoff: [bandit_state]
  rounds: [{id: r0}, {id: r1}, {id: r2}]
""".strip()
        + "\n",
        encoding="utf-8",
    )
    run_simulation(str(config), output_dir=str(tmp_path / "out"))
    trace = _read_jsonl(tmp_path / "out/simulation_trace.jsonl")
    trials = [
        sum(arm["trials"] for arm in row["mechanism_diagnostics"]["bandit_state"].values())
        for row in trace
    ]
    assert trials == [1, 2, 3]
    assert trace[0]["conditions"]["state_received"] == []
    assert trace[1]["conditions"]["state_received"] == ["bandit_state"]


def test_budget_pacing_uses_shared_participant_state_for_multiple_products(tmp_path):
    values = tmp_path / "values.json"
    _values(
        values,
        [
            {"user_id": "buyer", "task_id": "task", "product_id": "a", "value": 100},
            {"user_id": "buyer", "task_id": "task", "product_id": "b", "value": 100},
        ],
    )
    config = tmp_path / "simulation.yaml"
    config.write_text(
        """
simulation:
  values: values.json
  mechanism:
    name: pricing.posted_price
    params: {default_price: 20}
  supply: {a: 1, b: 1}
  demand: {buyer: 2}
  participants:
    - buyer_id: buyer
      strategy: {name: strategy.budget_pacing, params: {total_budget: 100}}
  rounds: [{id: r0}, {id: r1}]
""".strip()
        + "\n",
        encoding="utf-8",
    )
    payload = run_simulation(str(config), output_dir=str(tmp_path / "out"))
    state = payload["final_strategy_states"]["buyer"]["__participant__"]
    assert payload["participant_totals"]["buyer"]["payment"] == pytest.approx(80)
    assert state["spent"] == pytest.approx(80)
    assert state["spent"] <= 100


@register_strategy("test.invalid_nonfinite_strategy")
class _InvalidStrategy(BaseBidStrategy):
    name = "test.invalid_nonfinite_strategy"

    def decide(self, *, true_value, state, observation, rng, context):
        return StrategyDecision(float("inf"))


def test_simulation_rejects_nonfinite_strategy_output(tmp_path):
    values = tmp_path / "values.json"
    _values(
        values,
        [{"user_id": "buyer", "task_id": "task", "product_id": "p", "value": 20}],
    )
    config = tmp_path / "simulation.yaml"
    config.write_text(
        """
simulation:
  values: values.json
  mechanism: {name: pricing.posted_price}
  participants:
    - {buyer_id: buyer, strategy: test.invalid_nonfinite_strategy}
  num_rounds: 1
""".strip()
        + "\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="produced invalid bid"):
        run_simulation(str(config), output_dir=str(tmp_path / "out"))


def test_phase_five_analysis_builds_rankings_comparisons_and_lineage(tmp_path):
    benchmark_dir = tmp_path / "benchmark"
    analysis_dir = tmp_path / "analysis"
    run_benchmark(
        "configs/benchmark/phase_three_market_benchmark.yaml", output_dir=str(benchmark_dir)
    )
    payload = run_analysis(
        "configs/analysis/phase_five_market_analysis.yaml",
        benchmark_path=str(benchmark_dir / "market_benchmark.json"),
        output_dir=str(analysis_dir),
    )

    assert payload["schema_version"] == "dvmk.market_analysis/v1"
    assert payload["leaderboard_rows"] == 16
    assert payload["comparison_rows"] == 10
    leaderboard = _read_jsonl(analysis_dir / "leaderboard.jsonl")
    comparisons = _read_jsonl(analysis_dir / "comparisons.jsonl")
    lineage = json.loads((analysis_dir / "lineage.json").read_text(encoding="utf-8"))
    assert {row["leaderboard_id"] for row in leaderboard} == {
        "run_true_welfare",
        "long_horizon_welfare",
    }
    assert all(row["rank"] is not None for row in leaderboard)
    assert all(row["pairs"] == 6 for row in comparisons)
    assert lineage["schema_version"] == "dvmk.experiment_lineage/v1"
    assert lineage["distribution_ids"] == {"default": "phase_two_distribution_research"}
    for artifact in payload["artifacts"].values():
        path = analysis_dir / artifact["path"]
        assert artifact["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()


def test_analysis_rejects_tampered_benchmark_artifact(tmp_path):
    benchmark_dir = tmp_path / "benchmark"
    run_benchmark(
        "configs/benchmark/phase_three_market_benchmark.yaml", output_dir=str(benchmark_dir)
    )
    with (benchmark_dir / "benchmark_runs.jsonl").open("a", encoding="utf-8") as stream:
        stream.write("{}\n")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        run_analysis(
            "configs/analysis/phase_five_market_analysis.yaml",
            benchmark_path=str(benchmark_dir / "market_benchmark.json"),
            output_dir=str(tmp_path / "analysis"),
        )


def test_failure_witnesses_and_constraint_exclusion_are_explicit(tmp_path):
    benchmark_dir = tmp_path / "benchmark"
    analysis_dir = tmp_path / "analysis"
    run_benchmark(
        "configs/benchmark/phase_three_market_benchmark.yaml", output_dir=str(benchmark_dir)
    )
    summary_path = benchmark_dir / "market_benchmark.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    runs_path = benchmark_dir / "benchmark_runs.jsonl"
    rows = _read_jsonl(runs_path)
    rows[0]["properties"]["capacity_feasible"] = False
    rows[0]["property_details"]["capacity_violations"] = {"research_dataset": 1}
    runs_path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    summary["artifacts"]["runs"]["sha256"] = hashlib.sha256(runs_path.read_bytes()).hexdigest()
    summary_path.write_text(json.dumps(summary), encoding="utf-8")

    payload = run_analysis(
        "configs/analysis/phase_five_market_analysis.yaml",
        benchmark_path=str(summary_path),
        output_dir=str(analysis_dir),
    )
    witnesses = _read_jsonl(analysis_dir / "failure_witnesses.jsonl")
    leaderboard = _read_jsonl(analysis_dir / "leaderboard.jsonl")
    assert payload["failure_witnesses"] == 1
    assert witnesses[0]["failed_properties"] == ["capacity_feasible"]
    affected = next(
        row
        for row in leaderboard
        if row["leaderboard_id"] == "run_true_welfare"
        and row["group"]["mechanism_id"] == rows[0]["mechanism_id"]
        and row["group"]["bid_policy_id"] == rows[0]["bid_policy_id"]
    )
    assert affected["constraint_failures"] == 1
    assert affected["observations"] == 5


def test_bootstrap_interval_is_seeded_and_validated():
    first = bootstrap_mean_interval([1, 2, 4, 8], samples=200, seed=9)
    second = bootstrap_mean_interval([1, 2, 4, 8], samples=200, seed=9)
    assert first == second
    assert first["ci_lower"] <= first["mean"] <= first["ci_upper"]
    with pytest.raises(ValueError, match="confidence"):
        bootstrap_mean_interval([1], confidence=1.0)
