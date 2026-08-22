# Pricing Package

The pricing package implements market mechanisms that convert user-specific data values into allocation and payment results.

Pricing keeps the legacy `values[buyer][product]` mechanism view while preserving complete task-specific values. Explicit multi-task aggregation and the versioned research artifact contract are documented in [the phase-one research interfaces](../../../docs/research_interfaces_phase1.md).

A pricing mechanism receives:

- `values`: user-specific valuation results from the valuation stage;
- `bids`: buyer bids, either generated from values or explicitly configured;
- `supply`: product capacity or license count;
- `demand`: buyer-side demand limits;
- `market_context`: mechanism-specific information such as seller asks or product menus.

It returns:

- allocation;
- buyer payments;
- seller revenue;
- welfare;
- mechanism diagnostics.

## Implemented Mechanisms

### `pricing.posted_price`

A take-it-or-leave-it posted price mechanism.

A buyer receives product `p` if:

```text
bid_i,p >= posted_price_p
```

and capacity is still available.

Payment:

```text
payment_i = posted_price_p
```

This is useful for catalogs, API products, subscriptions, and standard non-exclusive data licenses.

---

### `pricing.first_price_auction`

A sealed-bid first-price auction.

For each product, bids are ranked from high to low. The top bidders up to product capacity win.

Payment:

```text
payment_i = bid_i
```

This mechanism is simple and revenue-transparent, but it is generally not truthful in the standard private-value setting.

---

### `pricing.second_price_market`

A Vickrey-style second-price market.

For a single product with one unit:

```text
payment_winner = max(reserve_price, second_highest_bid)
```

For multiple identical licenses:

```text
payment_winner = max(reserve_price, highest_losing_bid)
```

This is suitable for small license auctions where the product is homogeneous and bidders have unit demand.

---

### `pricing.vcg`

An exact VCG mechanism for small unit-demand data-product markets.

Allocation:

```text
x* = argmax_x sum_i bid_i(x)
```

Payment:

```text
payment_i = W*_{-i} - W_{-i}(x*)
```

where `W*_{-i}` is the maximum reported welfare achievable without buyer `i`, and `W_{-i}(x*)` is the welfare of other buyers under the chosen allocation.

This implementation uses exhaustive search and is intended for small demos and correctness tests. For large combinatorial markets, replace the exhaustive solver with an ILP or specialized optimization backend.

---

### `pricing.mcafee_double_auction`

A McAfee-style double auction for matching multiple buyers and multiple data suppliers.

Buyers are sorted by descending bid:

```text
b1 >= b2 >= ...
```

Sellers are sorted by ascending ask:

```text
s1 <= s2 <= ...
```

The mechanism finds the largest breakeven index `k` such that:

```text
b_k >= s_k
```

Then it either trades at a feasible midpoint price or applies one-unit trade reduction. It is useful for platform-style data marketplaces with multiple data suppliers.

---

### `pricing.menu_pricing`

A posted menu pricing mechanism for data rights bundles.

Each option can represent a different product variant, such as:

* preview data;
* full dataset;
* API access;
* non-exclusive license;
* exclusive license;
* internal-only use;
* commercial use.

Buyer surplus for option `o`:

```text
surplus_i,o = value_i(product_o) * value_multiplier_o - price_o
```

The buyer chooses the available option with the highest non-negative surplus.

## Bid Configuration

Truthful bids generated from valuation results:

```yaml
bids:
  mode: truthful
```

Shaded bids:

```yaml
bids:
  mode: shaded
  shading: 0.9
```

Explicit bids:

```yaml
bids:
  entries:
    - buyer_id: buyer_a
      product_id: product_1
      bid_value: 12000.0
    - buyer_id: buyer_b
      product_id: product_1
      bid_value: 9000.0
```

## Running a Pricing Mechanism

```bash
PYTHONPATH=src python -m dvmk.cli price \
  --config configs/pricing/vcg_market.yaml \
  --values outputs/demo/valuation/value_results.json \
  --output outputs/demo/pricing_vcg
```

The main output is:

```text
payments.json
```

It contains allocation, payments, seller revenue, welfare, diagnostics, and the bids used in the run.




## Optional Mechanism Design Modules

### `pricing.externality_vcg`

VCG-style mechanism with directed competitive externalities.

It is useful when giving the same data to one buyer changes the utility of another buyer. For example, if two direct competitors both receive the same high-value training dataset, each buyer's strategic advantage may be reduced.

Reported welfare:

```text
W(x) = sum_i bid_i(x) - ExternalityPenalty(x)
Payment:
payment_i = W^*_{-i} - W_{-i}(x^*)
```

The current implementation uses exact exhaustive search and is intended for small markets.

---

### `pricing.budget_procurement`

A budget-constrained data procurement baseline.
The platform has a fixed budget and chooses supplier units by contribution-per-price:

```text
score_j = contribution_j / ask_price_j
```

The selected suppliers are paid their asks until the budget is exhausted.
This is a practical procurement baseline, not a truthful dominant-strategy procurement mechanism.

---

### `pricing.contribution_fairshare`

A revenue-sharing mechanism for data products built from multiple contributors.
After buyers pay for the product, revenue is split across contributors according to normalized contribution scores:

```text
share_s = contribution_s / sum_k contribution_k
payment_s = product_revenue * share_s
```

This is useful when valuation or influence scores are available for raw data suppliers, annotators, cleaning pipelines, or rights providers.

---

### `pricing.no_arbitrage_projection`

A posted-pricing mechanism with no-arbitrage projection for related data products.
Supported constraints include:

```text
subset_price <= parent_price
parent_price <= sum(child_prices)
lower_quality_price <= higher_quality_price
```

The mechanism adjusts base prices into a simple no-arbitrage region before applying posted-price allocation.

---

### `pricing.freshness_posted_price`

A dynamic posted-price mechanism for time-sensitive data.
Price:

```text
price_p = base_price_p * exp(-lambda * age_days_p) * demand_multiplier_p
```

The demand multiplier increases when demand is high relative to supply and is clipped to a configured range.
This is useful for fresh IoT data, news data, traffic data, product-interface data, policy data, or any data whose value decays over time.

## Research-Oriented Mechanism Design Extensions

These implementations are executable small-market research references. They expose assumptions and diagnostics, but they are not substitutes for a production-scale optimizer or an empirical incentive audit.

### `pricing.core_selecting_auction`

Use this for complementary data packages, such as a buyer bidding for image labels and text annotations together. Package bids are XOR by default because `demand[buyer_id]` defaults to one.

```yaml
mechanism:
  name: pricing.core_selecting_auction
  params: {max_package_bids: 20, max_buyers: 10}
supply: {images: 1, text: 1}
demand: {bundle_buyer: 1, image_buyer: 1, text_buyer: 1}
market_context:
  package_bids:
    - {bid_id: bundle, buyer_id: bundle_buyer, items: [images, text], bid_value: 100}
    - {bid_id: images, buyer_id: image_buyer, items: [images], bid_value: 70}
    - {bid_id: text, buyer_id: text_buyer, items: [text], bid_value: 70}
```

The winner-determination problem is solved exactly by feasible-subset enumeration. Buyer payments begin at VCG. For every bidder coalition `C`, the mechanism enforces the seller-revenue core inequality:

```text
sum(payment_i for winning i outside C)
  >= optimal_reported_welfare(C) - reported_value(winners inside C)
```

Violated constraints are repaired with capped water-filling toward winner bid values. In the example, the two single-item bids win with welfare 140. Their VCG payments total only 60, but the bundle bidder can block at 100; core payments therefore rise to 50 + 50. Diagnostics include VCG payments, per-bidder uplift, binding coalition previews, maximum core deficit, IR, and solver complexity.

This follows the core-selecting combinatorial-auction line of Day and Raghavan (2007) and Day and Cramton (2012). Core selection reduces coalition/blocking deficits but generally loses dominant-strategy truthfulness. The exact solver is exponential, `O(2^package_bids * 2^buyers)`, and intentionally rejects instances above configured limits.

Run:

```bash
dvmk price \
  --config configs/pricing/core_selecting_auction.yaml \
  --values outputs/demo/valuation/value_results.json \
  --output outputs/demo/pricing_core
```

### `pricing.contextual_bandit_posted_price`

Use this for repeated markets where a platform learns conversion at a finite price grid from observable buyer/product context. Each `(product, price)` arm maintains a ridge-regression covariance matrix and response vector. The policy first samples every arm, then maximizes:

```text
price * clip(predicted_conversion + alpha * uncertainty, 0, 1)
```

It implements a disjoint LinUCB-style policy, following the contextual-bandit foundation of Li et al. (2010), adapted to posted-price revenue. Each round updates conversion with the accepted/rejected offer. `diagnostics.bandit_state` is JSON-serializable; pass it back as `market_context.bandit_state` for the next batch.

```yaml
mechanism:
  name: pricing.contextual_bandit_posted_price
  params:
    price_grid: [2500, 5000, 7500]
    context_features: [task_fit, urgency]
    alpha: 0.8
    ridge: 1.0
    min_trials_per_arm: 1
```

Bid entries provide `constraints.context`. Context vectors must have a stable schema. Logged deployment should preserve the chosen price, propensity/policy version, acceptance, stock state, and context so offline evaluation does not mistake selective exposure for random data. Posted offers avoid bid-dependent price calculation, but the mechanism is not incentive compatible if a buyer can manipulate context fields.

### `pricing.proportional_share_procurement`

Use this when a platform buys supplier records or datasets under a hard budget and has an additive contribution/quality score for each offered unit. Candidates are ordered by contribution per reported cost and admitted only when their ask satisfies the current proportional budget share. A binary-search removal/reinsertion calculation estimates each selected unit's critical cost; the payment is capped by its final budget share.

```yaml
mechanism:
  name: pricing.proportional_share_procurement
  params: {budget: 10000, value_field: contribution}
market_context:
  asks:
    records:
      - {seller_id: supplier_a, ask_price: 1200, contribution: 0.30}
      - {seller_id: supplier_b, ask_price: 1800, contribution: 0.40}
```

The result reports unit threshold payments, seller totals, remaining budget, individual rationality, and budget feasibility. This is an engineering implementation of the proportional-share family introduced in budget-feasible mechanism design by Singer (2010), with an explicit numeric critical-payment calculation. Its incentive interpretation assumes single-parameter seller costs and additive, public, non-negative platform contributions. Correlated records, submodular contribution estimation, false-name suppliers, or strategic quality reports require a stronger model.

## Choosing and comparing mechanisms

| Market condition | Start with | Do not claim without further analysis |
|---|---|---|
| Standard catalog, stable price | `posted_price` | revenue optimality |
| One homogeneous license | `second_price_market` | truthfulness with interdependent values |
| Small unit-demand allocation | `vcg` | scalability |
| Complementary package bids | `core_selecting_auction` | DSIC |
| Repeated contextual sales | `contextual_bandit_posted_price` | unbiased offline performance |
| Two-sided homogeneous market | `mcafee_double_auction` | efficiency for heterogeneous bundles |
| Hard-budget data acquisition | `proportional_share_procurement` | truthfulness outside stated assumptions |

For a controlled benchmark, hold fixed the market instances, true values, bid policy, supply, demand, seller costs, and random/state initialization. Compare at least true welfare, revenue/spend, allocation rate, IR violations, budget deficit, coalition/core deficit, runtime, and sensitivity to bid shading. Mechanism diagnostics distinguish reported welfare from true-value welfare where the interface provides both.
