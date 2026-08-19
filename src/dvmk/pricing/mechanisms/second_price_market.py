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


@register_mechanism("pricing.second_price_market")
class SecondPriceMarket(BaseMarketMechanism):
    """Independent multi-unit Vickrey-style second-price markets."""

    name = "pricing.second_price_market"

    def __init__(self, reserve_price: float = 0.0):
        self.reserve_price = float(reserve_price)

    def run(self, values, bids, supply, demand, market_context):
        grouped = group_by_product(valid_bids(bids, self.reserve_price))
        buyer_used = defaultdict(int)
        allocation = defaultdict(list)
        payments = defaultdict(float)
        seller_revenue = defaultdict(float)
        winners = []
        clearing_prices = {}

        for product_id, product_bids in grouped.items():
            capacity = capacity_of(supply, product_id, 1)
            ranked = sorted(product_bids, key=lambda b: (-float(b.bid_value), b.buyer_id))

            product_winners = []
            losing_bids = []

            for bid in ranked:
                if len(product_winners) < capacity and buyer_used[bid.buyer_id] < demand_of(demand, bid.buyer_id, 10**9):
                    product_winners.append(bid)
                else:
                    losing_bids.append(bid)

            if not product_winners:
                continue

            highest_losing_bid = float(losing_bids[0].bid_value) if losing_bids else self.reserve_price
            price = max(self.reserve_price, highest_losing_bid)
            clearing_prices[product_id] = clean_money(price)

            for winner in product_winners:
                allocation[winner.buyer_id].append(product_id)
                payments[winner.buyer_id] += price
                seller_revenue[product_id] += price
                buyer_used[winner.buyer_id] += 1
                winners.append(winner)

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
                "clearing_prices": clearing_prices,
                "truthful_for_single_item_private_value_case": True,
            },
        )