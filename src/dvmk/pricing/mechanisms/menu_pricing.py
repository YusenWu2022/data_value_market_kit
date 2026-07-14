from __future__ import annotations

from collections import defaultdict

from dvmk.pricing.base import BaseMarketMechanism, PricingResult
from dvmk.pricing.registry import register_mechanism
from dvmk.pricing.utils import clean_money, value_of


@register_mechanism("pricing.menu_pricing")
class MenuPricingMechanism(BaseMarketMechanism):
    """Posted menu pricing for data rights bundles."""

    name = "pricing.menu_pricing"

    def __init__(self, menu: list[dict] | None = None):
        self.menu = menu or []

    def run(self, values, bids, supply, demand, market_context):
        menu = self.menu or market_context.get("menu", []) or []
        if not menu:
            raise ValueError("menu_pricing requires a non-empty menu in params.menu or market_context.menu")

        remaining_capacity = {
            str(opt["option_id"]): max(0, int(float(opt.get("capacity", 10**9))))
            for opt in menu
        }

        allocation = defaultdict(list)
        payments = defaultdict(float)
        seller_revenue = defaultdict(float)
        choices = {}

        buyers = sorted({b.buyer_id for b in bids})

        for buyer_id in buyers:
            best = None
            best_surplus = 0.0

            for opt in menu:
                option_id = str(opt["option_id"])
                if remaining_capacity[option_id] <= 0:
                    continue

                product_id = str(opt["product_id"])
                price = float(opt["price"])
                value_multiplier = float(opt.get("value_multiplier", 1.0))
                buyer_value = value_of(values, buyer_id, product_id, 0.0) * value_multiplier
                surplus = buyer_value - price

                if surplus > best_surplus:
                    best_surplus = surplus
                    best = (opt, buyer_value, surplus)

            if best is None:
                choices[buyer_id] = {"chosen": None, "surplus": 0.0}
                continue

            opt, buyer_value, surplus = best
            option_id = str(opt["option_id"])
            product_id = str(opt["product_id"])
            price = float(opt["price"])

            remaining_capacity[option_id] -= 1
            allocation[buyer_id].append(option_id)
            payments[buyer_id] += price
            seller_revenue[product_id] += price

            choices[buyer_id] = {
                "chosen": option_id,
                "product_id": product_id,
                "buyer_value": clean_money(buyer_value),
                "price": clean_money(price),
                "surplus": clean_money(surplus),
            }

        welfare = sum(choice.get("buyer_value", 0.0) for choice in choices.values())

        return PricingResult(
            mechanism=self.name,
            allocation=dict(allocation),
            payments={k: clean_money(v) for k, v in payments.items()},
            seller_revenue={k: clean_money(v) for k, v in seller_revenue.items()},
            welfare=clean_money(welfare),
            diagnostics={
                "menu_size": len(menu),
                "choices": choices,
                "remaining_capacity": remaining_capacity,
                "individual_rationality_by_choice": all(
                    c.get("surplus", 0.0) >= -1e-9
                    for c in choices.values()
                    if c.get("chosen") is not None
                ),
            },
        )