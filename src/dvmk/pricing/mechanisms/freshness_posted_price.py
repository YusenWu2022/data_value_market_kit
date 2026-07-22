from __future__ import annotations

import math
from collections import defaultdict
from datetime import date, datetime

from dvmk.pricing.base import BaseMarketMechanism, PricingResult
from dvmk.pricing.registry import register_mechanism
from dvmk.pricing.utils import capacity_of, clean_money, group_by_product


def _parse_date(value):
    if value is None:
        return None
    if isinstance(value, date):
        return value
    text = str(value)
    try:
        return datetime.fromisoformat(text).date()
    except ValueError:
        return None


@register_mechanism("pricing.freshness_posted_price")
class FreshnessAdjustedPostedPrice(BaseMarketMechanism):
    """Dynamic posted price with freshness decay and supply-demand adjustment."""

    name = "pricing.freshness_posted_price"

    def __init__(
        self,
        base_prices: dict | None = None,
        default_base_price: float = 0.0,
        decay_lambda: float = 0.002,
        demand_elasticity: float = 0.2,
        min_multiplier: float = 0.3,
        max_multiplier: float = 2.0,
        current_date: str | None = None,
    ):
        self.base_prices = {str(k): float(v) for k, v in (base_prices or {}).items()}
        self.default_base_price = float(default_base_price)
        self.decay_lambda = float(decay_lambda)
        self.demand_elasticity = float(demand_elasticity)
        self.min_multiplier = float(min_multiplier)
        self.max_multiplier = float(max_multiplier)
        self.current_date = _parse_date(current_date) or date.today()

    def _age_days(self, product_id, market_context):
        meta = (market_context.get("product_metadata", {}) or {}).get(product_id, {}) or {}

        if "age_days" in meta:
            return max(0.0, float(meta["age_days"]))

        collected_at = _parse_date(meta.get("collected_at"))
        if collected_at is None:
            return 0.0

        return max(0.0, float((self.current_date - collected_at).days))

    def _price(self, product_id, demand_count, supply_count, market_context):
        base = float(self.base_prices.get(product_id, self.default_base_price))
        age_days = self._age_days(product_id, market_context)

        freshness_multiplier = math.exp(-self.decay_lambda * age_days)

        pressure = demand_count / max(float(supply_count), 1.0)
        demand_multiplier = pressure ** self.demand_elasticity if pressure > 0 else self.min_multiplier
        demand_multiplier = max(self.min_multiplier, min(self.max_multiplier, demand_multiplier))

        price = base * freshness_multiplier * demand_multiplier
        return max(0.0, price), freshness_multiplier, demand_multiplier, age_days

    def run(self, values, bids, supply, demand, market_context):
        grouped = group_by_product(bids)
        allocation = defaultdict(list)
        payments = defaultdict(float)
        seller_revenue = defaultdict(float)
        price_table = {}

        for product_id, product_bids in grouped.items():
            capacity = capacity_of(supply, product_id, 1)
            price, fresh_mul, demand_mul, age_days = self._price(
                product_id,
                demand_count=len(product_bids),
                supply_count=capacity,
                market_context=market_context,
            )

            price_table[product_id] = {
                "price": clean_money(price),
                "age_days": clean_money(age_days),
                "freshness_multiplier": clean_money(fresh_mul),
                "demand_multiplier": clean_money(demand_mul),
            }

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

        return PricingResult(
            mechanism=self.name,
            allocation=dict(allocation),
            payments={k: clean_money(v) for k, v in payments.items()},
            seller_revenue={k: clean_money(v) for k, v in seller_revenue.items()},
            welfare=clean_money(sum(payments.values())),
            diagnostics={
                "price_table": price_table,
                "decay_lambda": self.decay_lambda,
                "demand_elasticity": self.demand_elasticity,
                "current_date": self.current_date.isoformat(),
                "price_formula": "base_price * exp(-lambda * age_days) * demand_multiplier",
            },
        )