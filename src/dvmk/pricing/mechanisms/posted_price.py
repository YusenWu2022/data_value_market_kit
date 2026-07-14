from __future__ import annotations

from collections import defaultdict

from dvmk.pricing.base import BaseMarketMechanism, PricingResult
from dvmk.pricing.registry import register_mechanism
from dvmk.pricing.utils import capacity_of, clean_money, demand_of, value_of


@register_mechanism("pricing.posted_price")
class PostedPriceMechanism(BaseMarketMechanism):
    """Take-it-or-leave-it posted pricing for data products."""

    name = "pricing.posted_price"

    def __init__(
        self,
        default_price: float = 0.0,
        posted_prices: dict | None = None,
        allocation_order: str = "bid_desc",
    ):
        self.default_price = float(default_price)
        self.posted_prices = posted_prices or {}
        self.allocation_order = allocation_order

    def _price(self, product_id: str) -> float:
        return float(self.posted_prices.get(product_id, self.default_price))

    def run(self, values, bids, supply, demand, market_context):
        product_used = defaultdict(int)
        buyer_used = defaultdict(int)
        allocation = defaultdict(list)
        payments = defaultdict(float)
        seller_revenue = defaultdict(float)
        accepted = []
        rejected = []

        ordered_bids = list(bids)
        if self.allocation_order == "bid_desc":
            ordered_bids.sort(key=lambda b: (b.product_id, -float(b.bid_value), b.buyer_id))
        else:
            ordered_bids.sort(key=lambda b: (b.product_id, b.buyer_id))

        for bid in ordered_bids:
            price = self._price(bid.product_id)

            if float(bid.bid_value) < price:
                rejected.append({"buyer_id": bid.buyer_id, "product_id": bid.product_id, "reason": "bid_below_price"})
                continue
            if product_used[bid.product_id] >= capacity_of(supply, bid.product_id, 1):
                rejected.append({"buyer_id": bid.buyer_id, "product_id": bid.product_id, "reason": "capacity_exhausted"})
                continue
            if buyer_used[bid.buyer_id] >= demand_of(demand, bid.buyer_id, 10**9):
                rejected.append({"buyer_id": bid.buyer_id, "product_id": bid.product_id, "reason": "demand_exhausted"})
                continue

            allocation[bid.buyer_id].append(bid.product_id)
            payments[bid.buyer_id] += price
            seller_revenue[bid.product_id] += price
            product_used[bid.product_id] += 1
            buyer_used[bid.buyer_id] += 1
            accepted.append(bid)

        welfare = sum(value_of(values, b.buyer_id, b.product_id, b.bid_value) for b in accepted)

        return PricingResult(
            mechanism=self.name,
            allocation=dict(allocation),
            payments={k: clean_money(v) for k, v in payments.items()},
            seller_revenue={k: clean_money(v) for k, v in seller_revenue.items()},
            welfare=clean_money(welfare),
            diagnostics={
                "num_bids": len(bids),
                "num_accepted": len(accepted),
                "posted_prices": self.posted_prices,
                "default_price": self.default_price,
                "rejected_preview": rejected[:20],
                "individual_rationality_if_bid_is_wtp": all(
                    float(b.bid_value) >= self._price(b.product_id) for b in accepted
                ),
            },
        )