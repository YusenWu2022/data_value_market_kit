from __future__ import annotations

from collections import defaultdict

from dvmk.pricing.base import BaseMarketMechanism, PricingResult
from dvmk.pricing.registry import register_mechanism
from dvmk.pricing.utils import (
    capacity_of,
    clean_money,
    demand_of,
    group_by_product,
    valid_bids,
    value_of,
)


@register_mechanism("pricing.first_price_auction")
class FirstPriceAuction(BaseMarketMechanism):
    """Independent multi-unit first-price sealed-bid auctions."""

    name = "pricing.first_price_auction"

    def __init__(self, reserve_price: float = 0.0):
        self.reserve_price = float(reserve_price)

    def run(self, values, bids, supply, demand, market_context):
        grouped = group_by_product(valid_bids(bids, self.reserve_price))
        buyer_used = defaultdict(int)
        allocation = defaultdict(list)
        payments = defaultdict(float)
        seller_revenue = defaultdict(float)
        winners = []

        for product_id, product_bids in grouped.items():
            capacity = capacity_of(supply, product_id, 1)
            ranked = sorted(product_bids, key=lambda b: (-float(b.bid_value), b.buyer_id))
            used = 0

            for bid in ranked:
                if used >= capacity:
                    break
                if buyer_used[bid.buyer_id] >= demand_of(demand, bid.buyer_id, 10**9):
                    continue

                allocation[bid.buyer_id].append(product_id)
                payments[bid.buyer_id] += float(bid.bid_value)
                seller_revenue[product_id] += float(bid.bid_value)
                buyer_used[bid.buyer_id] += 1
                used += 1
                winners.append(bid)

        welfare = sum(value_of(values, b.buyer_id, b.product_id, b.bid_value) for b in winners)

        return PricingResult(
            mechanism=self.name,
            allocation=dict(allocation),
            payments={k: clean_money(v) for k, v in payments.items()},
            seller_revenue={k: clean_money(v) for k, v in seller_revenue.items()},
            welfare=clean_money(welfare),
            diagnostics={
                "num_bids": len(bids),
                "num_eligible_bids": sum(len(v) for v in grouped.values()),
                "num_winners": len(winners),
                "reserve_price": self.reserve_price,
                "truthful_in_private_value_model": False,
            },
        )