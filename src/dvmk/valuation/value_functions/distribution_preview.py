from __future__ import annotations

from dvmk.valuation.base import BaseValuator, ValueResult
from dvmk.valuation.registry import register_valuator


@register_valuator("valuation.distribution_preview_value")
class DistributionPreviewValuator(BaseValuator):
    """Convert preview-distribution fit into a user/task-specific value.

    value = base_price
            * distribution_fit
            * quality_anchor
            * user_multiplier
            * rights_multiplier
            - adoption_cost
    """

    name = "valuation.distribution_preview_value"

    def __init__(
        self,
        base_price: float = 10000.0,
        currency: str = "USD",
        distribution_metric: str = "distribution_fit_mmd",
        quality_metric: str | None = None,
    ):
        self.base_price = float(base_price)
        self.currency = currency
        self.distribution_metric = distribution_metric
        self.quality_metric = quality_metric

    def value(self, evaluation_vector, user_context, task_context, rights_bundle, cost_context):
        distribution_fit = float(evaluation_vector.get(self.distribution_metric, 0.0))

        if self.quality_metric:
            quality_anchor = float(evaluation_vector.get(self.quality_metric, 1.0))
        else:
            quality_anchor = 1.0

        user_multiplier = float(user_context.get("value_multiplier", 1.0))
        task_multiplier = float(task_context.get("task_multiplier", 1.0))
        rights_multiplier = float(rights_bundle.get("multiplier", 1.0))
        adoption_cost = float(cost_context.get("adoption_cost", 0.0))

        raw_value = (
            self.base_price
            * distribution_fit
            * quality_anchor
            * user_multiplier
            * task_multiplier
            * rights_multiplier
        )
        final_value = max(0.0, raw_value - adoption_cost)

        return ValueResult(
            product_id=task_context.get("product_id", "product"),
            user_id=user_context.get("user_id", "buyer"),
            task_id=task_context.get("task_id", "task"),
            value=round(final_value, 6),
            currency=self.currency,
            components={
                "base_price": self.base_price,
                "distribution_fit": round(distribution_fit, 6),
                "quality_anchor": round(quality_anchor, 6),
                "user_multiplier": user_multiplier,
                "task_multiplier": task_multiplier,
                "rights_multiplier": rights_multiplier,
                "adoption_cost": adoption_cost,
                "raw_value": round(raw_value, 6),
            },
            explanation={
                "distribution_metric": self.distribution_metric,
                "quality_metric": self.quality_metric,
                "interpretation": "Higher preview-reference distribution similarity increases value.",
            },
        )