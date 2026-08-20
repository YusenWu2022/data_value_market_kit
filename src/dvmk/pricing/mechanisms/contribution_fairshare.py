from __future__ import annotations

from collections import defaultdict

from dvmk.pricing.base import BaseMarketMechanism, PricingResult
from dvmk.pricing.registry import register_mechanism
from dvmk.pricing.utils import capacity_of, clean_money, group_by_product, valid_bids, value_of


@register_mechanism("pricing.contribution_fairshare")
class ContributionFairShareMechanism(BaseMarketMechanism):
    """Allocate products to buyers and split revenue among contributors."""

    name = "pricing.contribution_fairshare"

    def __init__(
        self,
        reserve_price: float = 0.0,
        payment_rule: str = "bid",
        posted_prices: dict | None = None,
        min_contribution: float = 0.0,
    ):
        self.reserve_price = float(reserve_price)
        self.payment_rule = payment_rule
        self.posted_prices = posted_prices or {}
        self.min_contribution = float(min_contribution)

    def _winner_payment(self, bid):
        if self.payment_rule == "bid":
            return float(bid.bid_value)
        if self.payment_rule == "posted_price":
            return float(self.posted_prices.get(bid.product_id, self.reserve_price))
        raise ValueError(f"Unsupported payment_rule: {self.payment_rule}")

    @staticmethod
    def _contributors(market_context, product_id):
        rows = (
            market_context.get("seller_contributions", {})
            .get(product_id, [])
        )
        return list(rows or [])

    def _split_revenue(self, market_context, product_id, revenue):
        contributors = [
            r for r in self._contributors(market_context, product_id)
            if float(r.get("contribution", 0.0)) >= self.min_contribution
        ]

        if not contributors:
            return {f"{product_id}_owner": revenue}

        total = sum(max(0.0, float(r.get("contribution", 0.0))) for r in contributors)
        if total <= 0:
            share = revenue / len(contributors)
            return {str(r["seller_id"]): share for r in contributors}

        return {
            str(r["seller_id"]): revenue * max(0.0, float(r.get("contribution", 0.0))) / total
            for r in contributors
        }

    def run(self, values, bids, supply, demand, market_context):
        grouped = group_by_product(valid_bids(bids, self.reserve_price))
        allocation = defaultdict(list)
        payments = defaultdict(float)
        seller_revenue = defaultdict(float)
        product_revenue = defaultdict(float)
        winners = []

        for product_id, product_bids in grouped.items():
            capacity = capacity_of(supply, product_id, 1)
            ranked = sorted(product_bids, key=lambda b: (-float(b.bid_value), b.buyer_id))

            for bid in ranked[:capacity]:
                payment = self._winner_payment(bid)
                if float(bid.bid_value) + 1e-9 < payment:
                    continue

                allocation[bid.buyer_id].append(product_id)
                payments[bid.buyer_id] += payment
                product_revenue[product_id] += payment
                winners.append(bid)

        split_details = {}
        for product_id, revenue in product_revenue.items():
            split = self._split_revenue(market_context, product_id, revenue)
            split_details[product_id] = {k: clean_money(v) for k, v in split.items()}
            for seller_id, amount in split.items():
                seller_revenue[seller_id] += amount

        welfare = sum(value_of(values, b.buyer_id, b.product_id, b.bid_value) for b in winners)

        return PricingResult(
            mechanism=self.name,
            allocation=dict(allocation),
            payments={k: clean_money(v) for k, v in payments.items()},
            seller_revenue={k: clean_money(v) for k, v in seller_revenue.items()},
            welfare=clean_money(welfare),
            diagnostics={
                "num_winners": len(winners),
                "payment_rule": self.payment_rule,
                "product_revenue": {k: clean_money(v) for k, v in product_revenue.items()},
                "fairshare_splits": split_details,
            },
        )