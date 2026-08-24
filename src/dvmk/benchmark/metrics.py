"""Mechanism-agnostic outcome metrics and conservative property checks."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from typing import Any

from dvmk.pricing.base import Bid, PricingResult
from dvmk.pricing.utils import capacity_of, demand_of


def _finite_sum(values) -> float:
    result = sum(float(value) for value in values)
    if not math.isfinite(result):
        raise ValueError("Benchmark outcome contains a non-finite monetary value")
    return result


def _allocated_units(allocation: dict[str, list[str]]) -> list[tuple[str, str]]:
    return [
        (str(buyer_id), str(product_id))
        for buyer_id, products in allocation.items()
        for product_id in products
    ]


def measure_outcome(
    result: PricingResult,
    *,
    values: dict[str, dict[str, float]],
    bids: list[Bid],
    supply: dict[str, Any],
    demand: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, bool | None], dict[str, Any]]:
    """Measure one result using true values rather than mechanism-reported welfare.

    Generic checks intentionally cover only properties expressible through the
    common pricing protocol. A mechanism's stronger truthfulness/core claims
    remain in its own diagnostics and require mechanism-specific experiments.
    """

    units = _allocated_units(result.allocation)
    buyer_ids = set(values) | {bid.buyer_id for bid in bids} | set(result.allocation)
    bid_lookup: dict[tuple[str, str], float] = {}
    for bid in bids:
        key = (bid.buyer_id, bid.product_id)
        bid_lookup[key] = max(float(bid.bid_value), bid_lookup.get(key, -math.inf))

    valued_units = [
        (buyer, product) for buyer, product in units if product in values.get(buyer, {})
    ]
    reported_units = [unit for unit in units if unit in bid_lookup]
    true_welfare = _finite_sum(values[buyer][product] for buyer, product in valued_units)
    reported_welfare = _finite_sum(bid_lookup[unit] for unit in reported_units)
    total_payments = _finite_sum(result.payments.values())
    buyer_payments = _finite_sum(
        payment for buyer, payment in result.payments.items() if buyer in buyer_ids
    )
    seller_revenue = _finite_sum(result.seller_revenue.values())
    seller_payments_raw = result.diagnostics.get("seller_payments")
    seller_payout = (
        _finite_sum(seller_payments_raw.values())
        if isinstance(seller_payments_raw, dict)
        else None
    )

    product_counts = Counter(product for _, product in units)
    buyer_counts = Counter(buyer for buyer, _ in units)
    capacity_violations = {
        product: count - capacity_of(supply, product, 1)
        for product, count in product_counts.items()
        if count > capacity_of(supply, product, 1)
    }
    demand_violations = {
        buyer: count - demand_of(demand, buyer, 10**9)
        for buyer, count in buyer_counts.items()
        if count > demand_of(demand, buyer, 10**9)
    }

    allocated_value_by_buyer: dict[str, float] = defaultdict(float)
    for buyer, product in units:
        allocated_value_by_buyer[buyer] += float(values.get(buyer, {}).get(product, 0.0))
    ir_violations = {
        buyer: float(result.payments.get(buyer, 0.0)) - allocated_value
        for buyer, allocated_value in allocated_value_by_buyer.items()
        if float(result.payments.get(buyer, 0.0)) > allocated_value + 1e-8
    }
    for buyer in buyer_ids:
        if buyer not in allocated_value_by_buyer and float(result.payments.get(buyer, 0.0)) > 1e-8:
            ir_violations[buyer] = float(result.payments[buyer])

    weak_budget_balance = (
        buyer_payments + 1e-8 >= seller_payout if seller_payout is not None else None
    )
    true_value_coverage = len(valued_units) == len(units)
    properties: dict[str, bool | None] = {
        "capacity_feasible": not capacity_violations,
        "demand_feasible": not demand_violations,
        "nonnegative_payments": all(float(value) >= -1e-8 for value in result.payments.values()),
        "true_value_coverage": true_value_coverage,
        "buyer_individual_rationality": not ir_violations if true_value_coverage else None,
        "weak_budget_balance": weak_budget_balance,
    }
    metrics = {
        "allocated_units": len(units),
        "allocation_rate": len(units) / len(bids) if bids else 0.0,
        "valued_allocated_units": len(valued_units),
        "reported_bid_allocated_units": len(reported_units),
        "true_value_coverage_rate": len(valued_units) / len(units) if units else 1.0,
        "reported_bid_coverage_rate": len(reported_units) / len(units) if units else 1.0,
        "true_welfare": true_welfare,
        "reported_welfare": reported_welfare,
        "mechanism_reported_welfare": float(result.welfare),
        "buyer_payments": buyer_payments,
        "total_payments": total_payments,
        "seller_revenue": seller_revenue,
        "seller_payout": seller_payout,
        "buyer_utility": true_welfare - buyer_payments,
        "platform_surplus": (
            buyer_payments - seller_payout if seller_payout is not None else None
        ),
        "num_bids": len(bids),
    }
    details = {
        "capacity_violations": capacity_violations,
        "demand_violations": demand_violations,
        "buyer_ir_violations": ir_violations,
    }
    return metrics, properties, details
