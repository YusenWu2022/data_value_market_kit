# Pricing Package

The pricing package implements market mechanisms that convert user-specific data values into allocation and payment results.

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
The current implementation uses exact exhaustive search and is intended for small markets.

---
pricing.budget_procurement
A budget-constrained data procurement baseline.
The platform has a fixed budget and chooses supplier units by contribution-per-price:
score_j = contribution_j / ask_price_j
The selected suppliers are paid their asks until the budget is exhausted.
This is a practical procurement baseline, not a truthful dominant-strategy procurement mechanism.

---
pricing.contribution_fairshare
A revenue-sharing mechanism for data products built from multiple contributors.
After buyers pay for the product, revenue is split across contributors according to normalized contribution scores:
share_s = contribution_s / sum_k contribution_k
payment_s = product_revenue * share_s
This is useful when valuation or influence scores are available for raw data suppliers, annotators, cleaning pipelines, or rights providers.

---
pricing.no_arbitrage_projection
A posted-pricing mechanism with no-arbitrage projection for related data products.
Supported constraints include:
subset_price <= parent_price
parent_price <= sum(child_prices)
lower_quality_price <= higher_quality_price
The mechanism adjusts base prices into a simple no-arbitrage region before applying posted-price allocation.

---
pricing.freshness_posted_price
A dynamic posted-price mechanism for time-sensitive data.
Price:
price_p = base_price_p * exp(-lambda * age_days_p) * demand_multiplier_p
The demand multiplier increases when demand is high relative to supply and is clipped to a configured range.
This is useful for fresh IoT data, news data, traffic data, product-interface data, policy data, or any data whose value decays over time.
