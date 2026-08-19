from __future__ import annotations

from collections import defaultdict

from dvmk.pricing.base import BaseMarketMechanism, PricingResult
from dvmk.pricing.registry import register_mechanism
from dvmk.pricing.utils import (
    allocation_welfare,
    brute_force_welfare_maximizer,
    clean_money,
    valid_bids,
)


@register_mechanism("pricing.vcg")
class VCGMechanism(BaseMarketMechanism):
    """Exact VCG mechanism for small unit-demand data-product markets."""

    name = "pricing.vcg"

    def __init__(self, reserve_price: float = 0.0, max_bids: int = 22):
        self.reserve_price = float(reserve_price)
        self.max_bids = int(max_bids)

    def run(self, values, bids, supply, demand, market_context):
        eligible = valid_bids(bids, self.reserve_price)

        winners, reported_welfare = brute_force_welfare_maximizer(
            eligible, supply, demand, max_bids=self.max_bids
        )

        allocation = defaultdict(list)
        payments = defaultdict(float)
        seller_revenue = defaultdict(float)

        for winner in winners:
            without_i_bids = [b for b in eligible if b.buyer_id != winner.buyer_id]

            _, without_i_welfare = brute_force_welfare_maximizer(
                without_i_bids, supply, demand, max_bids=self.max_bids
            )

            others_in_chosen = [b for b in winners if b.buyer_id != winner.buyer_id]
            others_welfare_in_chosen = sum(float(b.bid_value) for b in others_in_chosen)

            externality = max(0.0, without_i_welfare - others_welfare_in_chosen)
            payment = max(self.reserve_price, externality)

            allocation[winner.buyer_id].append(winner.product_id)
            payments[winner.buyer_id] += payment
            seller_revenue[winner.product_id] += payment

        true_welfare = allocation_welfare(values, winners)

        return PricingResult(
            mechanism=self.name,
            allocation=dict(allocation),
            payments={k: clean_money(v) for k, v in payments.items()},
            seller_revenue={k: clean_money(v) for k, v in seller_revenue.items()},
            welfare=clean_money(true_welfare),
            diagnostics={
                "num_bids": len(bids),
                "num_eligible_bids": len(eligible),
                "num_winners": len(winners),
                "reported_welfare": clean_money(reported_welfare),
                "reserve_price": self.reserve_price,
                "dominant_strategy_truthful_under_standard_vcg_assumptions": True,
                "solver": "exact_exhaustive_search",
                "max_bids": self.max_bids,
            },
        )