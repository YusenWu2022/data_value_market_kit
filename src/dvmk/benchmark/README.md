# Market Benchmark Package

This package compares existing DVMK pricing mechanisms without changing the
`Distribution → Evaluation → Valuation → Pricing` contracts. It consumes a
versioned valuation artifact, constructs controlled bid policies and market
rounds, calls the existing `BaseMarketMechanism.run` protocol, and emits
mechanism-agnostic outcome metrics and conservative property checks.

It is intended for Data-in-Market and mechanism-design experiments, including
long-horizon pricing. It is not a marketplace service, an agent/role model, or a
claim that generic checks prove incentive compatibility.

## Run the built-in benchmark

```bash
dvmk benchmark \
  --config configs/benchmark/phase_three_market_benchmark.yaml \
  --output outputs/demo/market_benchmark
```

The example runs four mechanisms, two bidding policies, three ordered rounds,
and two repetitions: `4 × 2 × 3 × 2 = 48` market runs.

## Configuration

```yaml
benchmark:
  id: market_comparison
  seed: 42
  values: ../../examples/data/benchmark_values.json
  repetitions: 3
  discount_factor: 0.95
  task_aggregation: error

  supply: {dataset: 2}
  demand: {buyer_a: 1, buyer_b: 1}

  bid_policies:
    - {id: truthful, mode: truthful}
    - {id: shaded_80, mode: shaded, shading: 0.8}

  rounds:
    - {id: launch, value_multiplier: 1.0}
    - id: mature
      value_multiplier: 0.85
      active_buyers: [buyer_a, buyer_b]
    - id: stale
      value_multiplier: 0.65
      product_value_multipliers: {dataset: 0.9}
      bid_policy: {shading: 0.7}
      supply: {dataset: 3}
      market_context: {product_metadata: {dataset: {age_days: 90}}}

  mechanisms:
    - id: second_price
      name: pricing.second_price_market
      params: {reserve_price: 30}
    - id: learned_price
      name: pricing.contextual_bandit_posted_price
      params: {price_grid: [40, 60, 80]}
      state_handoff: [bandit_state]
```

The CLI `--values` argument overrides `benchmark.values`. Relative values paths
are resolved against the benchmark configuration directory. The runner accepts
the valuation schemas already accepted by Pricing and uses the same explicit
multi-task aggregation rules. Therefore it never silently collapses multiple
task values.

To compare market outcomes produced by different Distribution/Evaluation/
Valuation conditions in one controlled study, use named instances:

```yaml
instances:
  - {id: iid, values: artifacts/iid/value_results.json}
  - id: supplier_overlap
    values: artifacts/overlap/value_results.json
    value_multiplier: 0.95
    supply: {dataset: 3}
```

`instance_id` remains a separate dimension in run, sequence, and aggregate
artifacts; each valuation file is hashed as an input artifact. `--values` may
override a single configured instance but is rejected for a multi-instance
benchmark because the intended mapping would be ambiguous.

Defaults can be set at benchmark level and overridden at mechanism or round
level. `supply`, `demand`, and `market_context` are recursively merged. A round
can scale values globally, by buyer, or by product with non-negative finite
multipliers. Bids are then generated from the scaled value matrix, so truthful
and shaded strategies remain comparable against the same round-specific true
values. `active_buyers` and `active_products` model arrivals or product
availability by filtering that round's bids. A round-level `bid_policy` mapping
can override part of the sequence policy, for example to study increasing bid
shading or to provide round-specific logged entries.

Explicit bid entries use the existing Pricing shape:

```yaml
bid_policies:
  - id: logged_bids
    entries:
      - {buyer_id: buyer_a, product_id: dataset, bid_value: 75}
```

## Long-horizon state

Every `(mechanism, bid policy, repetition)` combination is an independent
ordered sequence. State is reset between sequences and can be handed from one
round to the next explicitly:

```yaml
state_handoff:
  bandit_state: bandit_state
```

The mapping is `market_context target key → previous diagnostics path`.
Dot-separated diagnostic paths are supported. A shorthand list maps each key to
itself. Missing state fails with a precise error instead of silently restarting
the mechanism. Each round also receives deterministic `benchmark_seed` and
`benchmark_round` context fields for stochastic plugins.

Sequence artifacts contain cumulative and discounted forms of every applicable
numeric metric. `discount_factor` must be in `[0, 1]`; round zero has weight one.

## Metrics and checks

The runner recomputes outcome metrics from allocation, the scaled true value
matrix, bids, and payments. It does not trust a mechanism's `welfare` field as
the only welfare definition.

Per-run metrics include:

- true-value welfare and reported-bid welfare;
- the mechanism's own reported welfare for comparison;
- buyer payments, total payments, seller revenue, and known seller payouts;
- buyer utility, known platform surplus, allocation count/rate, and runtime;
- true-value and reported-bid coverage of allocated units.

Generic property checks include:

- supply/capacity feasibility;
- buyer-demand feasibility;
- non-negative payments;
- buyer individual rationality when every allocated unit has a true value;
- weak budget balance when seller payouts are explicitly reported.

`null` means a property is not identifiable through the common protocol. For
example, one-sided mechanisms expose seller revenue but not necessarily seller
payout, so the generic runner does not invent a platform-surplus or
budget-balance result. If an allocation lacks matching values, it reports
coverage failure and makes buyer IR not applicable instead of treating the
unknown value as zero.

These checks do not establish DSIC, Bayesian incentive compatibility, core
membership, false-name resistance, privacy, or equilibrium behavior. Such claims
need mechanism-specific deviation grids, type distributions, coalition models,
or proofs. Mechanism-specific diagnostics are retained verbatim in each run row.

## Artifacts

The runner writes atomically:

```text
market_benchmark.json
benchmark_runs.jsonl
benchmark_sequences.jsonl
```

Schemas are:

```text
dvmk.market_benchmark/v1
dvmk.market_benchmark_run/v1
dvmk.market_benchmark_sequence/v1
```

The summary records the redacted benchmark configuration, matrix dimensions,
per-run and per-sequence aggregates, property pass/fail/not-applicable counts,
artifact record counts and SHA-256, valuation/distribution lineage, and standard
DVMK run metadata. Every run also preserves its effective multipliers, bid
policy, mechanism parameters, supply, demand, configured market context, and
state-handoff keys. Credential-like fields and URL credentials/query strings are
redacted from artifacts. Aggregate
statistics report mean, population standard deviation, minimum, maximum, and
observation count for each numeric metric.

Runtime is retained but should not be compared across machines without a
controlled environment. Repetitions are useful for stochastic mechanism plugins;
deterministic mechanisms naturally produce identical economic outcomes.

## Extending the benchmark

Any registered Pricing plugin can be benchmarked through repeatable
`--plugin-file`; it does not need a second benchmark adapter. The mechanism must
continue returning `PricingResult` and JSON-serializable diagnostics. Use
`market_context.benchmark_seed` when the plugin requires randomness, and expose
reusable state in diagnostics when it should support long-horizon evaluation.
