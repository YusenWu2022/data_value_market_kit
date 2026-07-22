from __future__ import annotations

from collections import defaultdict
from itertools import combinations
from typing import Dict, Iterable, List, Optional, Set

from dvmk.pricing.base import BaseMarketMechanism, Bid, PricingResult
from dvmk.pricing.registry import register_mechanism
from dvmk.pricing.utils import clean_money, is_feasible_subset, valid_bids


def _allocated_products(subset: Iterable[Bid]) -> Dict[str, Set[str]]:
    out: Dict[str, Set[str]] = defaultdict(set)
    for bid in subset:
        out[bid.buyer_id].add(bid.product_id)
    return dict(out)


def _externality_penalty(
    subset: List[Bid],
    externalities: List[dict],
    agents: Optional[Set[str]] = None,
) -> float:
    """Directed negative externality.

    Each row means:
    affected_buyer loses `penalty` if other_buyer also receives the specified
    product. If product_id is omitted, the penalty applies when they share any
    allocated product.
    """
    allocated = _allocated_products(subset)
    penalty = 0.0

    for row in externalities:
        affected = str(row["affected_buyer_id"])
        other = str(row["other_buyer_id"])
        amount = float(row.get("penalty", 0.0))
        product_id = row.get("product_id")

        if agents is not None and affected not in agents:
            continue
        if affected not in allocated or other not in allocated:
            continue

        if product_id is None:
            if allocated[affected].intersection(allocated[other]):
                penalty += amount
        else:
            product_id = str(product_id)
            if product_id in allocated[affected] and product_id in allocated[other]:
                penalty += amount

    return penalty


def _subset_score(
    subset: List[Bid],
    externalities: List[dict],
    agents: Optional[Set[str]] = None,
) -> float:
    own_value = 0.0
    for bid in subset:
        if agents is None or bid.buyer_id in agents:
            own_value += float(bid.bid_value)

    return own_value - _externality_penalty(subset, externalities, agents)


def _best_externality_allocation(
    bids: List[Bid],
    supply: dict,
    demand: dict,
    externalities: List[dict],
    max_bids: int,
    agents: Optional[Set[str]] = None,
) -> tuple[List[Bid], float]:
    if len(bids) > max_bids:
        raise ValueError(
            f"externality_vcg exact search received {len(bids)} bids, "
            f"but max_bids={max_bids}. Use fewer bids or an optimization backend."
        )

    best_subset: List[Bid] = []
    best_score = 0.0

    for r in range(1, len(bids) + 1):
        for subset_tuple in combinations(bids, r):
            subset = list(subset_tuple)
            if not is_feasible_subset(subset, supply, demand):
                continue

            score = _subset_score(subset, externalities, agents)
            if score > best_score:
                best_score = score
                best_subset = subset

    return best_subset, best_score


@register_mechanism("pricing.externality_vcg")
class ExternalityVCGMechanism(BaseMarketMechanism):
    """VCG allocation and payment with directed competitive externalities."""

    name = "pricing.externality_vcg"

    def __init__(self, reserve_price: float = 0.0, max_bids: int = 20):
        self.reserve_price = float(reserve_price)
        self.max_bids = int(max_bids)

    def run(self, values, bids, supply, demand, market_context):
        externalities = list(market_context.get("externalities", []) or [])
        eligible = valid_bids(bids, self.reserve_price)

        winners, reported_welfare = _best_externality_allocation(
            eligible,
            supply,
            demand,
            externalities,
            self.max_bids,
        )

        allocation = defaultdict(list)
        seller_revenue = defaultdict(float)

        for winner in winners:
            allocation[winner.buyer_id].append(winner.product_id)

        winning_buyers = sorted({w.buyer_id for w in winners})
        all_buyers = {b.buyer_id for b in eligible}
        payments = {}

        for buyer_id in winning_buyers:
            without_i_bids = [b for b in eligible if b.buyer_id != buyer_id]
            without_i_winners, without_i_welfare = _best_externality_allocation(
                without_i_bids,
                supply,
                demand,
                externalities,
                self.max_bids,
            )

            other_agents = all_buyers - {buyer_id}
            others_welfare_with_i = _subset_score(winners, externalities, other_agents)

            payment = max(self.reserve_price, without_i_welfare - others_welfare_with_i)
            payments[buyer_id] = clean_money(payment)

            for product_id in allocation[buyer_id]:
                seller_revenue[product_id] += payment / max(len(allocation[buyer_id]), 1)

        return PricingResult(
            mechanism=self.name,
            allocation=dict(allocation),
            payments={k: clean_money(v) for k, v in payments.items()},
            seller_revenue={k: clean_money(v) for k, v in seller_revenue.items()},
            welfare=clean_money(reported_welfare),
            diagnostics={
                "num_bids": len(bids),
                "num_eligible_bids": len(eligible),
                "num_winners": len(winners),
                "reported_welfare_with_externalities": clean_money(reported_welfare),
                "externality_rows": len(externalities),
                "payment_rule": "VCG externality payment",
                "solver": "exact_exhaustive_search",
            },
        )