from __future__ import annotations

from collections import defaultdict

from dvmk.pricing.base import BaseMarketMechanism, PricingResult
from dvmk.pricing.registry import register_mechanism
from dvmk.pricing.utils import clean_money


@register_mechanism("pricing.budget_procurement")
class BudgetFeasibleProcurement(BaseMarketMechanism):
    """Pay-as-bid greedy procurement under a platform budget.

    This mechanism is deterministic and useful as an engineering baseline.
    It does not claim dominant-strategy truthfulness.
    """

    name = "pricing.budget_procurement"

    def __init__(
        self,
        budget: float,
        score_field: str = "contribution",
        quality_field: str = "quality",
        min_quality: float = 0.0,
        tie_break: str = "lower_ask",
    ):
        self.budget = float(budget)
        self.score_field = score_field
        self.quality_field = quality_field
        self.min_quality = float(min_quality)
        self.tie_break = tie_break

    @staticmethod
    def _expand_asks(market_context):
        asks = []
        for product_id, rows in (market_context.get("asks", {}) or {}).items():
            for row in rows:
                quantity = max(1, int(float(row.get("quantity", 1))))
                for q in range(quantity):
                    item = dict(row)
                    item["product_id"] = str(product_id)
                    item["unit_index"] = q
                    item["seller_id"] = str(row["seller_id"])
                    item["ask_price"] = float(row["ask_price"])
                    asks.append(item)
        return asks

    def run(self, values, bids, supply, demand, market_context):
        asks = self._expand_asks(market_context)

        candidates = []
        for ask in asks:
            quality = float(ask.get(self.quality_field, 1.0))
            if quality < self.min_quality:
                continue

            ask_price = float(ask["ask_price"])
            if ask_price <= 0:
                continue

            contribution = float(ask.get(self.score_field, quality))
            ratio = contribution / ask_price

            candidates.append({
                **ask,
                "quality": quality,
                "contribution": contribution,
                "score_per_price": ratio,
            })

        candidates.sort(
            key=lambda r: (
                -r["score_per_price"],
                r["ask_price"] if self.tie_break == "lower_ask" else r["seller_id"],
            )
        )

        remaining_budget = self.budget
        selected = []
        seller_payments = defaultdict(float)
        seller_revenue = defaultdict(float)
        total_contribution = 0.0

        for row in candidates:
            ask_price = float(row["ask_price"])
            if ask_price > remaining_budget + 1e-9:
                continue

            selected.append(row)
            seller_payments[row["seller_id"]] += ask_price
            seller_revenue[row["product_id"]] += ask_price
            total_contribution += float(row["contribution"])
            remaining_budget -= ask_price

        allocation = {
            "platform": [
                f"{r['product_id']}::{r['seller_id']}::{r['unit_index']}"
                for r in selected
            ]
        }

        return PricingResult(
            mechanism=self.name,
            allocation=allocation,
            payments={"platform": clean_money(self.budget - remaining_budget)},
            seller_revenue={k: clean_money(v) for k, v in seller_revenue.items()},
            welfare=clean_money(total_contribution),
            diagnostics={
                "budget": clean_money(self.budget),
                "spent": clean_money(self.budget - remaining_budget),
                "remaining_budget": clean_money(remaining_budget),
                "num_candidates": len(candidates),
                "num_selected": len(selected),
                "seller_payments": {k: clean_money(v) for k, v in seller_payments.items()},
                "truthful": False,
                "selection_rule": "greedy contribution_per_price",
            },
        )