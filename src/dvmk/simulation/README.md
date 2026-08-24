# Repeated-Market Simulation

The simulation package adds stateful bidding policies around the existing
Pricing protocol. It does not introduce marketplace accounts, organizations,
contracts, or application roles. A participant is only a `buyer_id`, a set of
valued products, a policy, explicit policy state, and optional numeric/context
features.

## Run

```bash
dvmk simulate \
  --config configs/simulation/phase_four_strategy_simulation.yaml \
  --output outputs/demo/market_simulation
```

The runner reads the same valuation artifact as Pricing, applies round-specific
value/supply/demand/context conditions, asks each strategy for a `Bid`, executes
one registered mechanism, measures the outcome with the Benchmark metrics, then
feeds the observable outcome back into the strategy.

## Strategy protocol

Strategies subclass `BaseBidStrategy` and return `StrategyDecision`:

```python
class MyStrategy(BaseBidStrategy):
    name = "strategy.example"

    def decide(self, *, true_value, state, observation, rng, context):
        return StrategyDecision(
            bid_value=true_value * state.get("shading", 0.8),
            state=state,
            diagnostics={"rule": "example"},
        )

    def observe(self, *, state, observation, context):
        return {**state, "last_accept": observation["accepted"]}
```

Register with `register_strategy`. Strategy state must remain JSON-serializable;
the runner snapshots it after every outcome. The default `state_scope="product"`
gives each buyer-product pair independent state so arm statistics are not mixed.
A policy such as budget pacing can declare `state_scope="participant"`; it then
receives one exact buyer-level payment/utility observation per round and shares
state across that buyer's products. Every decision gets a stable seed derived
from the simulation seed, round, buyer, and product.

Built-ins are:

| Strategy | Behavior |
|---|---|
| `strategy.truthful` | Bid the non-negative true value. This is a behavior baseline, not a general truthfulness claim about the mechanism. |
| `strategy.fixed_shading` | Bid a fixed multiple of value; multipliers above one permit controlled overbidding studies. |
| `strategy.adaptive_shading` | Increase the multiplier after rejection and decrease it after acceptance within explicit bounds. |
| `strategy.epsilon_greedy_shading` | Learn realized utility over a finite set of multipliers with forced initial exploration and seeded epsilon exploration. |
| `strategy.budget_pacing` | Divide remaining budget across remaining rounds and active products, and update spend from identifiable payments. |

All emitted bids must be finite and non-negative. Invalid strategy output fails
before the mechanism runs.

## Configuration and observations

```yaml
simulation:
  values: ../../examples/data/benchmark_values.json
  mechanism:
    name: pricing.posted_price
    params: {posted_prices: {dataset: 60}}
  supply: {dataset: 2}
  demand: {buyer_a: 1, buyer_b: 1}
  participants:
    - buyer_id: buyer_a
      products: [dataset]
      strategy:
        name: strategy.adaptive_shading
        params: {initial_shading: 0.6, step: 0.1}
  rounds:
    - {id: launch, value_multiplier: 1.0}
    - {id: stale, value_multiplier: 0.7, active_buyers: [buyer_a]}
```

If participants are omitted, every buyer uses the configured
`default_strategy`, which defaults to truthful. Rounds support global,
buyer-specific, and product-specific value multipliers; active buyers/products;
and supply, demand, and market-context overrides. Mechanism diagnostics can be
passed to the next round through the same explicit `state_handoff` mapping used
by Benchmark.

The common Pricing result reports payments per buyer, not per buyer-product. If
a buyer wins exactly one item, its item payment and utility are identifiable. If
it wins several products, the runner records the product payment/utility as
`null` rather than inventing a split; buyer-level cumulative utility remains
exactly computable from total allocated true value minus total payment.

## Artifacts and limits

Outputs are:

```text
simulation_summary.json        dvmk.market_simulation/v1
simulation_trace.jsonl         dvmk.market_simulation_round/v1
```

They contain decisions, true values, bids, decision seeds, allocation, payments,
observations, state snapshots, mechanism diagnostics, Benchmark metrics and
properties, cumulative/discounted sequence metrics, participant totals,
artifact SHA-256, valuation/distribution lineage, and standard run metadata.

This is an executable policy simulator, not an equilibrium solver. Adaptive and
epsilon-greedy policies are research baselines; they do not prove rationality,
convergence, no-regret behavior, or incentive compatibility.
