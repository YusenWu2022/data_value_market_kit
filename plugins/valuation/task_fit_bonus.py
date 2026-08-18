from dvmk.valuation.base import BaseValuator, ValueResult
from dvmk.valuation.registry import register_valuator


@register_valuator("plugin.valuation.task_fit_bonus")
class TaskFitBonusValuator(BaseValuator):
    name = "plugin.valuation.task_fit_bonus"

    def __init__(
        self,
        base_price=10000.0,
        fit_metric="task_fit",
        threshold=0.8,
        bonus=2000.0,
        currency="USD",
    ):
        self.base_price = float(base_price)
        self.fit_metric = fit_metric
        self.threshold = float(threshold)
        self.bonus = float(bonus)
        self.currency = currency

    def value(
        self,
        evaluation_vector,
        user_context,
        task_context,
        rights_bundle,
        cost_context,
    ):
        fit = float(evaluation_vector.get(self.fit_metric, 0.0))
        user_multiplier = float(user_context.get("value_multiplier", 1.0))
        rights_multiplier = float(rights_bundle.get("multiplier", 1.0))
        adoption_cost = float(cost_context.get("adoption_cost", 0.0))
        fit_bonus = self.bonus if fit >= self.threshold else 0.0

        raw = self.base_price * fit * user_multiplier * rights_multiplier + fit_bonus
        final = max(0.0, raw - adoption_cost)

        return ValueResult(
            product_id=task_context.get("product_id", "product"),
            user_id=user_context.get("user_id", "buyer"),
            task_id=task_context.get("task_id", "task"),
            value=round(final, 6),
            currency=self.currency,
            components={
                "task_fit": fit,
                "base_price": self.base_price,
                "fit_bonus": fit_bonus,
                "adoption_cost": adoption_cost,
            },
            explanation={
                "fit_metric": self.fit_metric,
                "threshold": self.threshold,
            },
        )
