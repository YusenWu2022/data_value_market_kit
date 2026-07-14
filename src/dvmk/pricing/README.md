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




