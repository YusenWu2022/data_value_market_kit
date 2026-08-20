from __future__ import annotations

from collections import defaultdict

from dvmk.pricing.base import BaseMarketMechanism, PricingResult
from dvmk.pricing.registry import register_mechanism
from dvmk.pricing.utils import clean_money


@register_mechanism("pricing.proportional_share_procurement")
class ProportionalShareProcurement(BaseMarketMechanism):
    """Budget-feasible additive procurement with threshold payments."""

    name = "pricing.proportional_share_procurement"

    def __init__(
        self,
        budget: float,
        value_field: str = "contribution",
        min_value: float = 0.0,
        threshold_iterations: int = 50,
    ):
        self.budget = float(budget)
        self.value_field = value_field
        self.min_value = float(min_value)
        self.threshold_iterations = int(threshold_iterations)

    def _candidates(self, market_context):
        candidates = []
        for product_id, rows in (market_context.get("asks", {}) or {}).items():
            for index, row in enumerate(rows):
                quantity = max(1, int(float(row.get("quantity", 1))))
                for unit in range(quantity):
                    value = float(row.get(self.value_field, row.get("quality", 0.0)))
                    cost = float(row["ask_price"])
                    if value <= self.min_value or cost < 0 or cost > self.budget:
                        continue
                    candidates.append(
                        {
                            "key": f"{product_id}::{row['seller_id']}::{index}::{unit}",
                            "product_id": str(product_id),
                            "seller_id": str(row["seller_id"]),
                            "value": value,
                            "cost": cost,
                        }
                    )
        return candidates

    def _select(self, candidates, replaced_cost=None):
        replaced_cost = replaced_cost or {}
        rows = []
        for row in candidates:
            cost = float(replaced_cost.get(row["key"], row["cost"]))
            rows.append({**row, "effective_cost": cost, "density": row["value"] / max(cost, 1e-12)})
        rows.sort(key=lambda row: (-row["density"], row["effective_cost"], row["key"]))
        selected = []
        total_value = 0.0
        for row in rows:
            provisional_value = total_value + row["value"]
            proportional_cap = self.budget * row["value"] / provisional_value
            if row["effective_cost"] <= proportional_cap + 1e-10:
                selected.append(row)
                total_value = provisional_value
            else:
                break
        return selected

    def _critical_payment(self, winner, candidates, selected_value):
        low, high = winner["cost"], self.budget
        for _ in range(self.threshold_iterations):
            middle = (low + high) / 2.0
            selected = self._select(candidates, {winner["key"]: middle})
            if any(row["key"] == winner["key"] for row in selected):
                low = middle
            else:
                high = middle
        budget_share = self.budget * winner["value"] / max(selected_value, 1e-12)
        return max(winner["cost"], min(low, budget_share))

    def run(self, values, bids, supply, demand, market_context):
        candidates = self._candidates(market_context)
        selected = self._select(candidates)
        selected_value = sum(row["value"] for row in selected)
        payments_by_unit = {
            row["key"]: self._critical_payment(row, candidates, selected_value) for row in selected
        }
        total_payment = sum(payments_by_unit.values())
        if total_payment > self.budget + 1e-6:
            # This guard should not activate for the additive proportional-share rule.
            # It fails closed rather than silently emitting a non-budget-feasible result.
            raise RuntimeError(
                f"Threshold payments {total_payment:.6f} exceed procurement budget {self.budget:.6f}"
            )

        seller_payments = defaultdict(float)
        product_spend = defaultdict(float)
        for row in selected:
            payment = payments_by_unit[row["key"]]
            seller_payments[row["seller_id"]] += payment
            product_spend[row["product_id"]] += payment

        return PricingResult(
            mechanism=self.name,
            allocation={"platform": [row["key"] for row in selected]},
            payments={"platform": clean_money(total_payment)},
            seller_revenue={key: clean_money(value) for key, value in product_spend.items()},
            welfare=clean_money(selected_value),
            diagnostics={
                "budget": clean_money(self.budget),
                "remaining_budget": clean_money(self.budget - total_payment),
                "num_candidates": len(candidates),
                "num_selected": len(selected),
                "seller_payments": {
                    key: clean_money(value) for key, value in seller_payments.items()
                },
                "unit_threshold_payments": {
                    key: clean_money(value) for key, value in payments_by_unit.items()
                },
                "budget_feasible": total_payment <= self.budget + 1e-8,
                "individually_rational": all(
                    payments_by_unit[row["key"]] + 1e-8 >= row["cost"] for row in selected
                ),
                "selection_rule": "greedy_density_with_proportional_share_admission",
                "payment_rule": "binary_searched_critical_cost_capped_by_budget_share",
                "assumptions": "additive non-negative contributions and single-parameter seller costs",
            },
        )
