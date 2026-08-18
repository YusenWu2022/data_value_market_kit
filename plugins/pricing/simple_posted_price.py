from collections import defaultdict

from dvmk.pricing.base import BaseMarketMechanism, PricingResult
from dvmk.pricing.registry import register_mechanism


@register_mechanism("plugin.pricing.simple_posted_price")
class SimplePostedPrice(BaseMarketMechanism):
    name = "plugin.pricing.simple_posted_price"

    def __init__(self, price=5000.0):
        self.price = float(price)

    def run(self, values, bids, supply, demand, market_context):
        remaining = {k: int(v) for k, v in supply.items()}
        buyer_used = defaultdict(int)
        allocation = defaultdict(list)
        payments = defaultdict(float)
        seller_revenue = defaultdict(float)
        welfare = 0.0

        for bid in sorted(bids, key=lambda b: -float(b.bid_value)):
            product = bid.product_id
            buyer_limit = int(demand.get(bid.buyer_id, 10**9))
            if float(bid.bid_value) < self.price:
                continue
            if remaining.get(product, 1) <= 0:
                continue
            if buyer_used[bid.buyer_id] >= buyer_limit:
                continue

            allocation[bid.buyer_id].append(product)
            payments[bid.buyer_id] += self.price
            seller_revenue[product] += self.price
            remaining[product] = remaining.get(product, 1) - 1
            buyer_used[bid.buyer_id] += 1
            welfare += float(values.get(bid.buyer_id, {}).get(product, bid.bid_value))

        return PricingResult(
            mechanism=self.name,
            allocation=dict(allocation),
            payments={k: round(v, 6) for k, v in payments.items()},
            seller_revenue={k: round(v, 6) for k, v in seller_revenue.items()},
            welfare=round(welfare, 6),
            diagnostics={
                "posted_price": self.price,
                "remaining_supply": remaining,
            },
        )
