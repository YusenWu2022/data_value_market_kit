from dvmk.valuation.base import BaseValuator, ValueResult
from dvmk.valuation.registry import register_valuator


@register_valuator("valuation.weighted_user_task")
class WeightedUserTaskValuator(BaseValuator):
    """A minimal user/task-specific value function.

    The valuator computes:
        value = base_price * weighted_quality * rights_multiplier * user_multiplier - adoption_cost

    It is deliberately transparent and componentized so downstream pricing
    mechanisms can inspect the source of each value scalar.
    """

    name = "valuation.weighted_user_task"

    def __init__(self, base_price: float = 1000.0, currency: str = "USD", default_weight: float = 0.0):
        self.base_price = base_price
        self.currency = currency
        self.default_weight = default_weight

    def value(self, evaluation_vector, user_context, task_context, rights_bundle, cost_context):
        weights = task_context.get("metric_weights", {})
        if weights:
            numerator = 0.0
            denominator = 0.0
            for metric_name, weight in weights.items():
                numerator += float(weight) * float(evaluation_vector.get(metric_name, 0.0))
                denominator += abs(float(weight))
            quality = numerator / denominator if denominator else 0.0
        else:
            values = list(evaluation_vector.values())
            quality = sum(values) / max(len(values), 1)

        user_multiplier = float(user_context.get("value_multiplier", 1.0))
        rights_multiplier = float(rights_bundle.get("multiplier", 1.0))
        adoption_cost = float(cost_context.get("adoption_cost", 0.0))
        raw_value = self.base_price * quality * user_multiplier * rights_multiplier
        final_value = max(0.0, raw_value - adoption_cost)

        return ValueResult(
            product_id=task_context.get("product_id", "product"),
            user_id=user_context.get("user_id", "buyer"),
            task_id=task_context.get("task_id", "task"),
            value=round(final_value, 6),
            currency=self.currency,
            components={
                "weighted_quality": round(quality, 6),
                "base_price": float(self.base_price),
                "user_multiplier": user_multiplier,
                "rights_multiplier": rights_multiplier,
                "adoption_cost": adoption_cost,
                "raw_value": round(raw_value, 6),
            },
            explanation={"metric_weights": weights},
        )
