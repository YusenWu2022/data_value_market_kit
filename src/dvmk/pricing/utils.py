from __future__ import annotations

from collections import defaultdict
from itertools import combinations
from math import isfinite
from typing import Dict, Iterable, List, Tuple

from dvmk.pricing.base import Bid


def clean_money(x: float, digits: int = 6) -> float:
    return round(float(x), digits)


def value_of(values: Dict[str, Dict[str, float]], buyer_id: str, product_id: str, fallback: float = 0.0) -> float:
    return float(values.get(buyer_id, {}).get(product_id, fallback))


def capacity_of(supply: Dict[str, float], product_id: str, default: int = 1) -> int:
    try:
        return max(0, int(float(supply.get(product_id, default))))
    except (TypeError, ValueError):
        return default


def demand_of(demand: Dict[str, float], buyer_id: str, default: int = 10**9) -> int:
    try:
        return max(0, int(float(demand.get(buyer_id, default))))
    except (TypeError, ValueError):
        return default


def valid_bids(bids: Iterable[Bid], reserve_price: float = 0.0) -> List[Bid]:
    out: List[Bid] = []
    for bid in bids:
        if not isfinite(float(bid.bid_value)):
            continue
        if float(bid.bid_value) < float(reserve_price):
            continue
        out.append(bid)
    return out


def group_by_product(bids: Iterable[Bid]) -> Dict[str, List[Bid]]:
    grouped: Dict[str, List[Bid]] = defaultdict(list)
    for bid in bids:
        grouped[bid.product_id].append(bid)
    return dict(grouped)


def allocation_welfare(values: Dict[str, Dict[str, float]], winning_bids: Iterable[Bid]) -> float:
    return sum(value_of(values, b.buyer_id, b.product_id, b.bid_value) for b in winning_bids)


def bid_welfare(winning_bids: Iterable[Bid]) -> float:
    return sum(float(b.bid_value) for b in winning_bids)


def is_feasible_subset(subset: Iterable[Bid], supply: Dict[str, float], demand: Dict[str, float]) -> bool:
    product_used: Dict[str, int] = defaultdict(int)
    buyer_used: Dict[str, int] = defaultdict(int)

    for bid in subset:
        product_used[bid.product_id] += 1
        buyer_used[bid.buyer_id] += 1

        if product_used[bid.product_id] > capacity_of(supply, bid.product_id, 1):
            return False
        if buyer_used[bid.buyer_id] > demand_of(demand, bid.buyer_id, 10**9):
            return False

    return True


def brute_force_welfare_maximizer(
    bids: List[Bid],
    supply: Dict[str, float],
    demand: Dict[str, float],
    *,
    max_bids: int = 22,
) -> Tuple[List[Bid], float]:
    """Exact welfare maximization for small bid sets."""
    if len(bids) > max_bids:
        raise ValueError(
            f"VCG exact solver received {len(bids)} bids, but max_bids={max_bids}. "
            "Use fewer bids or replace this helper with an ILP/OR-Tools backend."
        )

    best_subset: List[Bid] = []
    best_score = 0.0
    n = len(bids)

    for r in range(1, n + 1):
        for subset_tuple in combinations(bids, r):
            subset = list(subset_tuple)
            if not is_feasible_subset(subset, supply, demand):
                continue
            score = bid_welfare(subset)
            if score > best_score:
                best_score = score
                best_subset = subset

    return best_subset, best_score