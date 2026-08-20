from __future__ import annotations

from collections import Counter
from typing import Any

from dvmk.valuation.base import BaseValuator, ValueResult
from dvmk.valuation.registry import register_valuator
from dvmk.valuation.symbolic import SymbolicPreferenceLearner


@register_valuator("valuation.reflective_symbolic")
class ReflectiveSymbolicValuator(BaseValuator):
    """Learn a formal, inspectable value expression from preference observations."""

    name = "valuation.reflective_symbolic"

    def __init__(
        self,
        base_price: float = 10000.0,
        currency: str = "USD",
        segment_by: str | None = None,
        min_segment_observations: int = 4,
        score_floor: float = 0.0,
        score_ceiling: float = 1.0,
        **learner_params,
    ):
        if segment_by not in {None, "user_id", "task_id"}:
            raise ValueError("segment_by must be null, user_id, or task_id")
        self.base_price = float(base_price)
        self.currency = currency
        self.segment_by = segment_by
        self.min_segment_observations = int(min_segment_observations)
        self.score_floor = float(score_floor)
        self.score_ceiling = float(score_ceiling)
        self.learner_params = learner_params
        self.global_model = None
        self.segment_models: dict[str, Any] = {}

    def fit_preferences(self, preferences: list[dict[str, Any]]) -> None:
        self.global_model = SymbolicPreferenceLearner(**self.learner_params).fit(preferences)
        if not self.segment_by:
            return
        counts = Counter(
            str(row[self.segment_by]) for row in preferences if row.get(self.segment_by) is not None
        )
        for segment, count in counts.items():
            if count < self.min_segment_observations:
                continue
            rows = [row for row in preferences if str(row.get(self.segment_by)) == segment]
            self.segment_models[segment] = SymbolicPreferenceLearner(
                **self.learner_params
            ).fit(rows)

    def _model(self, user_context, task_context):
        if self.global_model is None:
            raise RuntimeError("fit_preferences must be called before reflective symbolic valuation")
        if self.segment_by == "user_id":
            segment = str(user_context.get("user_id"))
        elif self.segment_by == "task_id":
            segment = str(task_context.get("task_id"))
        else:
            return self.global_model, "global"
        return self.segment_models.get(segment, self.global_model), (
            segment if segment in self.segment_models else "global_fallback"
        )

    def model_report(self):
        if self.global_model is None:
            return {}
        return {
            "global": self.global_model.report,
            "segments": {key: model.report for key, model in self.segment_models.items()},
            "segment_by": self.segment_by,
        }

    def value(self, evaluation_vector, user_context, task_context, rights_bundle, cost_context):
        model, selected_model = self._model(user_context, task_context)
        raw_score = float(model.predict(evaluation_vector))
        score = max(self.score_floor, min(self.score_ceiling, raw_score))
        user_multiplier = float(user_context.get("value_multiplier", 1.0))
        task_multiplier = float(task_context.get("task_multiplier", 1.0))
        rights_multiplier = float(rights_bundle.get("multiplier", 1.0))
        adoption_cost = float(cost_context.get("adoption_cost", 0.0))
        raw_value = (
            self.base_price * score * user_multiplier * task_multiplier * rights_multiplier
        )
        final_value = max(0.0, raw_value - adoption_cost)

        return ValueResult(
            product_id=task_context.get("product_id", "product"),
            user_id=user_context.get("user_id", "buyer"),
            task_id=task_context.get("task_id", "task"),
            value=round(final_value, 6),
            currency=self.currency,
            components={
                "preference_score": round(score, 8),
                "latent_score": round(model.latent(evaluation_vector), 8),
                "base_price": self.base_price,
                "user_multiplier": user_multiplier,
                "task_multiplier": task_multiplier,
                "rights_multiplier": rights_multiplier,
                "adoption_cost": adoption_cost,
                "raw_value": round(raw_value, 6),
            },
            explanation={
                "formal_expression": model.expression(),
                "selected_model": selected_model,
                "fit_audit": model.report.get("best_audit", {}),
                "interpretation": (
                    "The expression was learned from rating/pairwise preferences; price, rights, "
                    "and adoption cost are applied after the learned preference score."
                ),
            },
        )
