# Benchmark Analysis, Leaderboards, and Lineage

The analysis package consumes `dvmk.market_benchmark/v1` and first verifies every
referenced run/sequence artifact by safe relative path, SHA-256, and record count.
Only then does it produce statistical comparisons or rankings.

```bash
dvmk analyze \
  --config configs/analysis/phase_five_market_analysis.yaml \
  --benchmark outputs/demo/market_benchmark/market_benchmark.json \
  --output outputs/demo/market_analysis
```

## Constraint-aware leaderboards

Leaderboards select a run or sequence metric, direction, grouping fields, and
required generic properties:

```yaml
leaderboards:
  - id: feasible_welfare
    artifact: runs
    metric: true_welfare
    direction: maximize
    group_by: [instance_id, mechanism_id, bid_policy_id]
    require_properties: [capacity_feasible, demand_feasible, true_value_coverage]
```

Failed observations are excluded by default and counted. A group with no valid
observations is `ineligible`; it is never assigned a numeric score or rank.
Eligible groups report mean, population standard deviation, percentile-bootstrap
confidence interval, sample count, failure count, and deterministic rank.

## Paired comparisons

Mechanisms or bid strategies can be compared on the same instance/round/repeat:

```yaml
comparisons:
  - id: mechanisms_vs_posted
    artifact: runs
    metric: true_welfare
    compare_field: mechanism_id
    baseline: posted_price
    group_by: [instance_id, bid_policy_id]
    paired_by: [round_id, repetition]
```

The output reports candidate-minus-baseline mean difference, paired bootstrap
interval, wins/ties/losses, and pair count. Duplicate pair keys fail explicitly.
Pairing reduces noise from comparing different scenarios but does not by itself
establish statistical independence or causal effects.

## Failure witnesses and lineage

Every failed generic property is copied into a bounded witness artifact with the
instance, mechanism, policy, round, repetition, and detailed violation data.
`lineage.json` links the analysis config and benchmark hash to verified benchmark
artifacts, upstream valuation inputs, valuation schemas, and distribution IDs.

Outputs are:

```text
market_analysis.json           dvmk.market_analysis/v1
leaderboard.jsonl              dvmk.market_leaderboard_row/v1
comparisons.jsonl              dvmk.market_comparison/v1
failure_witnesses.jsonl
lineage.json                   dvmk.experiment_lineage/v1
```

Bootstrap sampling is dependency-free, seeded, and configurable. Confidence
intervals summarize the observed experiment matrix; they do not correct an
invalid experimental design, selective reporting, dependent repetitions, or an
unrepresentative value/type distribution.
