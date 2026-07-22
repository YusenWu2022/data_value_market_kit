from __future__ import annotations

from collections import defaultdict

from dvmk.pricing.base import BaseMarketMechanism, PricingResult
from dvmk.pricing.registry import register_mechanism
from dvmk.pricing.utils import capacity_of, clean_money, group_by_product


@register_mechanism("pricing.no_arbitrage_projection")
class NoArbitrageProjectionPricing(BaseMarketMechanism):
    """Posted pricing after projecting product prices into a no-arbitrage region."""

    name = "pricing.no_arbitrage_projection"

    def __init__(
        self,
        base_prices: dict | None = None,
        default_price: float = 0.0,
        max_iter: int = 100,
        tol: float = 1e-9,
    ):
        self.base_prices = {str(k): float(v) for k, v in (base_prices or {}).items()}
        self.default_price = float(default_price)
        self.max_iter = int(max_iter)
        self.tol = float(tol)

    def _initial_prices(self, bids, market_context):
        prices = dict(self.base_prices)
        prices.update({
            str(k): float(v)
            for k, v in (market_context.get("base_prices", {}) or {}).items()
        })

        for bid in bids:
            prices.setdefault(bid.product_id, self.default_price)

        return prices

    def _project(self, prices, constraints):
        prices = dict(prices)
        violations = []

        for _ in range(self.max_iter):
            changed = False

            for c in constraints:
                relation = c.get("relation")

                if relation == "subset_le_parent":
                    child = str(c["child"])
                    parent = str(c["parent"])
                    if prices.get(child, 0.0) > prices.get(parent, 0.0) + self.tol:
                        prices[child] = prices[parent]
                        changed = True
                        violations.append(c)

                elif relation == "parent_le_sum_children":
                    parent = str(c["parent"])
                    children = [str(x) for x in c.get("children", [])]
                    upper = sum(prices.get(ch, 0.0) for ch in children)
                    if prices.get(parent, 0.0) > upper + self.tol:
                        prices[parent] = upper
                        changed = True
                        violations.append(c)

                elif relation == "lower_quality_le_higher_quality":
                    low = str(c["lower_quality"])
                    high = str(c["higher_quality"])
                    if prices.get(low, 0.0) > prices.get(high, 0.0) + self.tol:
                        prices[low] = prices[high]
                        changed = True
                        violations.append(c)

                else:
                    raise ValueError(f"Unsupported no-arbitrage relation: {relation}")

            if not changed:
                break

        return prices, violations

    def run(self, values, bids, supply, demand, market_context):
        constraints = list(market_context.get("constraints", []) or [])
        prices = self._initial_prices(bids, market_context)
        projected_prices, violations = self._project(prices, constraints)

        grouped = group_by_product(bids)
        allocation = defaultdict(list)
        payments = defaultdict(float)
        seller_revenue = defaultdict(float)

        for product_id, product_bids in grouped.items():
            price = float(projected_prices.get(product_id, self.default_price))
            capacity = capacity_of(supply, product_id, 1)
            ranked = sorted(product_bids, key=lambda b: (-float(b.bid_value), b.buyer_id))

            accepted = 0
            for bid in ranked:
                if accepted >= capacity:
                    break
                if float(bid.bid_value) + 1e-9 < price:
                    continue

                allocation[bid.buyer_id].append(product_id)
                payments[bid.buyer_id] += price
                seller_revenue[product_id] += price
                accepted += 1

        welfare = sum(payments.values())

        return PricingResult(
            mechanism=self.name,
            allocation=dict(allocation),
            payments={k: clean_money(v) for k, v in payments.items()},
            seller_revenue={k: clean_money(v) for k, v in seller_revenue.items()},
            welfare=clean_money(welfare),
            diagnostics={
                "original_prices": {k: clean_money(v) for k, v in prices.items()},
                "projected_prices": {k: clean_money(v) for k, v in projected_prices.items()},
                "num_constraints": len(constraints),
                "num_projection_adjustments": len(violations),
                "relations_supported": [
                    "subset_le_parent",
                    "parent_le_sum_children",
                    "lower_quality_le_higher_quality",
                ],
            },
        )