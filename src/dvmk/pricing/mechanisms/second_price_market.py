from collections import defaultdict
from dvmk.pricing.base import BaseMarketMechanism, PricingResult
from dvmk.pricing.registry import register_mechanism


@register_mechanism("pricing.second_price_market")
class SecondPriceMarket(BaseMarketMechanism):
    """A minimal multi-product second-price market.

    For each product, buyers are ranked by bid. Up to `supply[product_id]`
    winners receive access. Each winner pays the next losing bid when available,
    otherwise the reserve price.
    """

    name = "pricing.second_price_market"

    def __init__(self, reserve_price: float = 0.0):
        self.reserve_price = reserve_price

    def run(self, values, bids, supply, demand, market_context):
        by_product = defaultdict(list)
        for bid in bids:
            if bid.bid_value >= self.reserve_price:
                by_product[bid.product_id].append(bid)

        allocation = defaultdict(list)
        payments = defaultdict(float)
        seller_revenue = defaultdict(float)
        welfare = 0.0

        for product_id, product_bids in by_product.items():
            product_bids = sorted(product_bids, key=lambda b: b.bid_value, reverse=True)
            capacity = int(supply.get(product_id, 1))
            winners = product_bids[:capacity]
            next_bid = product_bids[capacity].bid_value if len(product_bids) > capacity else self.reserve_price
            price = max(self.reserve_price, next_bid)
            for winner in winners:
                allocation[winner.buyer_id].append(product_id)
                payments[winner.buyer_id] += price
                seller_revenue[product_id] += price
                welfare += float(values.get(winner.buyer_id, {}).get(product_id, winner.bid_value))

        diagnostics = {
            "num_bids": len(bids),
            "reserve_price": self.reserve_price,
            "allocated_products": sorted({p for ps in allocation.values() for p in ps}),
            "individual_rationality_assumed": True,
        }
        return PricingResult(
            mechanism=self.name,
            allocation=dict(allocation),
            payments={k: round(v, 6) for k, v in payments.items()},
            seller_revenue={k: round(v, 6) for k, v in seller_revenue.items()},
            welfare=round(welfare, 6),
            diagnostics=diagnostics,
        )
