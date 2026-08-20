from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from typing import Any

_EPS = 1e-12


def _metrics(payload: Any) -> dict[str, float]:
    if not isinstance(payload, dict):
        return {}
    nested = False
    for key in ("metrics", "evaluation_vector", "features"):
        if isinstance(payload.get(key), dict):
            payload = payload[key]
            nested = True
            break
    reserved = {
        "rating",
        "score",
        "choice",
        "record_type",
        "entity_type",
        "kind",
        "user_id",
        "task_id",
        "product_id",
        "timestamp",
    }
    out = {}
    for key, value in payload.items():
        if not nested and key in reserved:
            continue
        if isinstance(value, bool):
            out[str(key)] = float(value)
        elif isinstance(value, (int, float)) and math.isfinite(float(value)):
            out[str(key)] = float(value)
    return out


def _preference_examples(rows: list[dict[str, Any]]):
    ratings: list[tuple[dict[str, float], float]] = []
    pairs: list[tuple[dict[str, float], dict[str, float]]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        target = row.get("rating", row.get("score"))
        row_metrics = _metrics(row)
        if target is not None and row_metrics:
            ratings.append((row_metrics, float(target)))

        preferred = row.get("preferred", row.get("preferred_metrics"))
        rejected = row.get("rejected", row.get("rejected_metrics"))
        if preferred is not None and rejected is not None:
            left, right = _metrics(preferred), _metrics(rejected)
            if left and right:
                pairs.append((left, right))
            continue

        if row.get("left") is not None and row.get("right") is not None:
            left, right = _metrics(row["left"]), _metrics(row["right"])
            choice = str(row.get("choice", "left")).lower()
            if choice in {"right", "b", "2", "-1"}:
                left, right = right, left
            if left and right and choice not in {"tie", "equal", "0"}:
                pairs.append((left, right))
    return ratings, pairs


def _term_value(term: tuple[str, ...], metrics: dict[str, float]) -> float:
    value = 1.0
    for name in term:
        value *= float(metrics.get(name, 0.0))
    return value


def _term_name(term: tuple[str, ...]) -> str:
    if len(term) == 2 and term[0] == term[1]:
        return f"{term[0]}^2"
    return "*".join(term)


def _sigmoid(value: float) -> float:
    value = max(-40.0, min(40.0, value))
    return 1.0 / (1.0 + math.exp(-value))


@dataclass
class SymbolicModel:
    terms: list[tuple[str, ...]]
    coefficients: list[float]
    intercept: float
    means: list[float]
    scales: list[float]
    transform: str
    report: dict[str, Any]

    def latent(self, metrics: dict[str, float]) -> float:
        values = [_term_value(term, metrics) for term in self.terms]
        return self.intercept + sum(
            coefficient * (value - mean) / scale
            for coefficient, value, mean, scale in zip(
                self.coefficients, values, self.means, self.scales
            )
        )

    def predict(self, metrics: dict[str, float]) -> float:
        latent = self.latent(metrics)
        if self.transform == "sigmoid":
            return _sigmoid(latent)
        if self.transform == "clip":
            return max(0.0, min(1.0, latent))
        if self.transform == "identity":
            return latent
        raise ValueError(f"Unsupported symbolic output transform: {self.transform}")

    def expression(self, digits: int = 8) -> str:
        raw_intercept = self.intercept - sum(
            coefficient * mean / scale
            for coefficient, mean, scale in zip(self.coefficients, self.means, self.scales)
        )
        pieces = [f"{raw_intercept:.{digits}g}"]
        for term, coefficient, scale in zip(self.terms, self.coefficients, self.scales):
            raw_coefficient = coefficient / scale
            if abs(raw_coefficient) <= _EPS:
                continue
            sign = "+" if raw_coefficient >= 0 else "-"
            pieces.append(f" {sign} {abs(raw_coefficient):.{digits}g}*{_term_name(term)}")
        latent = "".join(pieces)
        if self.transform == "identity":
            return latent
        return f"{self.transform}({latent})"


class SymbolicPreferenceLearner:
    """Fit an auditable polynomial utility from ratings and pairwise preferences.

    Optimization combines squared rating loss and Bradley-Terry pairwise loss,
    applies elastic-net regularization, and repeats rule/LLM reflection rounds.
    The generated expression never executes Python or model-produced source code.
    """

    def __init__(
        self,
        *,
        degree: int = 2,
        max_terms: int = 40,
        learning_rate: float = 0.05,
        steps: int = 500,
        l1: float = 0.001,
        l2: float = 0.01,
        pairwise_weight: float = 1.0,
        rating_weight: float = 1.0,
        reflection_rounds: int = 3,
        prune_threshold: float = 1e-4,
        monotonicity: dict[str, str] | None = None,
        output_transform: str = "sigmoid",
        reflection_mode: str = "rules",
        llm_model: str | None = None,
        llm_temperature: float = 0.0,
    ):
        if degree not in {1, 2}:
            raise ValueError("symbolic degree must be 1 or 2")
        if reflection_mode not in {"rules", "llm", "hybrid"}:
            raise ValueError("reflection_mode must be rules, llm, or hybrid")
        if reflection_mode in {"llm", "hybrid"} and not llm_model:
            raise ValueError("llm_model is required when reflection_mode uses an LLM")
        if output_transform not in {"sigmoid", "clip", "identity"}:
            raise ValueError("output_transform must be sigmoid, clip, or identity")
        self.degree = degree
        self.max_terms = int(max_terms)
        self.learning_rate = float(learning_rate)
        self.steps = int(steps)
        self.l1 = float(l1)
        self.l2 = float(l2)
        self.pairwise_weight = float(pairwise_weight)
        self.rating_weight = float(rating_weight)
        self.reflection_rounds = max(1, int(reflection_rounds))
        self.prune_threshold = float(prune_threshold)
        self.monotonicity = {str(k): str(v).lower() for k, v in (monotonicity or {}).items()}
        self.output_transform = output_transform
        self.reflection_mode = reflection_mode
        self.llm_model = llm_model
        self.llm_temperature = float(llm_temperature)

    def _basis(self, metric_names: list[str]) -> list[tuple[str, ...]]:
        terms = [(name,) for name in metric_names]
        if self.degree >= 2:
            terms.extend((name, name) for name in metric_names)
            terms.extend(
                (left, right)
                for index, left in enumerate(metric_names)
                for right in metric_names[index + 1 :]
            )
        return terms[: self.max_terms]

    @staticmethod
    def _standardization(terms, examples):
        columns = [[_term_value(term, metrics) for metrics in examples] for term in terms]
        means = [sum(column) / max(1, len(column)) for column in columns]
        scales = []
        for column, mean in zip(columns, means):
            variance = sum((value - mean) ** 2 for value in column) / max(1, len(column))
            scales.append(max(math.sqrt(variance), 1e-6))
        return means, scales

    @staticmethod
    def _vector(metrics, terms, means, scales):
        return [
            (_term_value(term, metrics) - mean) / scale
            for term, mean, scale in zip(terms, means, scales)
        ]

    def _project_monotonicity(self, coefficients, terms):
        for index, term in enumerate(terms):
            if index in getattr(self, "_disabled_terms", set()):
                coefficients[index] = 0.0
                continue
            if len(term) != 1 or term[0] not in self.monotonicity:
                continue
            direction = self.monotonicity[term[0]]
            if direction in {"increasing", "positive", "+"}:
                coefficients[index] = max(0.0, coefficients[index])
            elif direction in {"decreasing", "negative", "-"}:
                coefficients[index] = min(0.0, coefficients[index])
            else:
                raise ValueError(
                    f"Unknown monotonic direction '{direction}' for metric {term[0]}"
                )

    def _optimize(self, rating_vectors, pair_vectors, coefficients, intercept, learning_rate):
        sample_count = max(1, len(rating_vectors) + len(pair_vectors))
        for step in range(self.steps):
            gradient = [0.0] * len(coefficients)
            intercept_gradient = 0.0
            for vector, target in rating_vectors:
                prediction = intercept + sum(c * x for c, x in zip(coefficients, vector))
                error = prediction - target
                intercept_gradient += self.rating_weight * error
                for index, value in enumerate(vector):
                    gradient[index] += self.rating_weight * error * value
            for preferred, rejected in pair_vectors:
                difference = sum(
                    coefficient * (left - right)
                    for coefficient, left, right in zip(coefficients, preferred, rejected)
                )
                logistic_gradient = -1.0 / (1.0 + math.exp(max(-40.0, min(40.0, difference))))
                for index, (left, right) in enumerate(zip(preferred, rejected)):
                    gradient[index] += self.pairwise_weight * logistic_gradient * (left - right)

            rate = learning_rate / math.sqrt(1.0 + step / 100.0)
            intercept -= rate * intercept_gradient / sample_count
            for index, coefficient in enumerate(coefficients):
                updated = coefficient - rate * (
                    gradient[index] / sample_count + self.l2 * coefficient
                )
                shrinkage = rate * self.l1
                coefficients[index] = math.copysign(
                    max(0.0, abs(updated) - shrinkage), updated
                )
            self._project_monotonicity(coefficients, self._current_terms)
        return coefficients, intercept

    def _audit(self, model, ratings, pairs):
        rating_rmse = None
        if ratings:
            errors = [(model.predict(metrics) - target) ** 2 for metrics, target in ratings]
            rating_rmse = math.sqrt(sum(errors) / len(errors))
        correct = sum(model.latent(preferred) > model.latent(rejected) for preferred, rejected in pairs)
        pairwise_accuracy = correct / len(pairs) if pairs else None

        monotonic_violations = 0
        audit_examples = [metrics for metrics, _ in ratings]
        audit_examples.extend(item for pair in pairs for item in pair)
        for metrics in audit_examples:
            for name, direction in self.monotonicity.items():
                delta = max(1e-4, abs(metrics.get(name, 0.0)) * 0.01)
                raised = dict(metrics)
                raised[name] = raised.get(name, 0.0) + delta
                change = model.latent(raised) - model.latent(metrics)
                if direction in {"increasing", "positive", "+"} and change < -1e-8:
                    monotonic_violations += 1
                if direction in {"decreasing", "negative", "-"} and change > 1e-8:
                    monotonic_violations += 1
        return {
            "rating_rmse": None if rating_rmse is None else round(rating_rmse, 8),
            "pairwise_accuracy": (
                None if pairwise_accuracy is None else round(pairwise_accuracy, 8)
            ),
            "monotonic_violations": monotonic_violations,
            "active_terms": sum(abs(value) > self.prune_threshold for value in model.coefficients),
        }

    @staticmethod
    def _quality(audit):
        accuracy = audit["pairwise_accuracy"] if audit["pairwise_accuracy"] is not None else 1.0
        rmse = audit["rating_rmse"] if audit["rating_rmse"] is not None else 0.0
        return accuracy - rmse - 0.01 * audit["monotonic_violations"]

    def _llm_reflect(self, model: SymbolicModel, audit: dict[str, Any], round_index: int):
        try:
            from litellm import completion
        except ImportError as exc:
            raise ImportError(
                "LLM reflection requires the 'llm' extra: python -m pip install -e '.[llm]'"
            ) from exc

        prompt = {
            "role": "You audit a symbolic data-value expression. Return JSON only.",
            "round": round_index,
            "expression": model.expression(),
            "audit": audit,
            "allowed_actions": {
                "remove_terms": ["term names to zero"],
                "monotonicity": {"metric": "increasing|decreasing"},
                "rationale": "short audit rationale",
            },
            "safety": "Do not return executable code; only the allowed JSON schema.",
        }
        response = completion(
            model=self.llm_model,
            messages=[{"role": "user", "content": json.dumps(prompt, ensure_ascii=False)}],
            temperature=self.llm_temperature,
        )
        content = response.choices[0].message.content
        match = re.search(r"\{.*\}", content or "", flags=re.DOTALL)
        if not match:
            raise ValueError("LLM reflector did not return a JSON object")
        proposal = json.loads(match.group(0))
        if not isinstance(proposal, dict):
            raise ValueError("LLM reflector response must be a JSON object")
        allowed = {"remove_terms", "monotonicity", "rationale"}
        return {key: value for key, value in proposal.items() if key in allowed}

    def fit(self, rows: list[dict[str, Any]]) -> SymbolicModel:
        ratings, pairs = _preference_examples(rows)
        if not ratings and not pairs:
            raise ValueError(
                "reflective_symbolic needs preference observations with rating/score + metrics, "
                "or preferred/rejected (or left/right + choice) metric objects"
            )
        metric_names = sorted(
            {
                name
                for metrics in [*[item[0] for item in ratings], *[x for pair in pairs for x in pair]]
                for name in metrics
            }
        )
        terms = self._basis(metric_names)
        self._current_terms = terms
        examples = [metrics for metrics, _ in ratings] + [x for pair in pairs for x in pair]
        means, scales = self._standardization(terms, examples)

        targets = [target for _, target in ratings]
        target_min = min(targets) if targets else None
        target_max = max(targets) if targets else None
        normalized_ratings = []
        optimization_ratings = []
        for metrics, target in ratings:
            if target_max is not None and target_max > target_min + _EPS:
                target = (target - target_min) / (target_max - target_min)
            elif targets:
                target = 0.5
            normalized_ratings.append((metrics, target))
            optimization_target = target
            if self.output_transform == "sigmoid":
                bounded = max(1e-4, min(1.0 - 1e-4, target))
                optimization_target = math.log(bounded / (1.0 - bounded))
            optimization_ratings.append((metrics, optimization_target))

        rating_vectors = [
            (self._vector(metrics, terms, means, scales), target)
            for metrics, target in optimization_ratings
        ]
        pair_vectors = [
            (
                self._vector(preferred, terms, means, scales),
                self._vector(rejected, terms, means, scales),
            )
            for preferred, rejected in pairs
        ]
        coefficients = [0.0] * len(terms)
        intercept = 0.0
        learning_rate = self.learning_rate
        history = []
        best = None
        self._disabled_terms: set[int] = set()

        for round_index in range(self.reflection_rounds):
            coefficients, intercept = self._optimize(
                rating_vectors, pair_vectors, coefficients, intercept, learning_rate
            )
            model = SymbolicModel(
                terms=terms,
                coefficients=list(coefficients),
                intercept=intercept,
                means=means,
                scales=scales,
                transform=self.output_transform,
                report={},
            )
            audit = self._audit(model, normalized_ratings, pairs)
            entry: dict[str, Any] = {"round": round_index + 1, **audit}

            if audit["monotonic_violations"] and self.reflection_mode in {"rules", "hybrid"}:
                disabled = []
                for index, term in enumerate(terms):
                    if len(term) > 1 and any(name in self.monotonicity for name in term):
                        self._disabled_terms.add(index)
                        coefficients[index] = 0.0
                        disabled.append(_term_name(term))
                entry["rule_actions"] = {
                    "disabled_non_monotone_interactions": disabled,
                    "reason": "sampled monotonicity audit failed",
                }

            if self.reflection_mode in {"llm", "hybrid"}:
                proposal = self._llm_reflect(model, audit, round_index + 1)
                entry["llm_proposal"] = proposal
                for name, direction in (proposal.get("monotonicity", {}) or {}).items():
                    if name in metric_names and direction in {"increasing", "decreasing"}:
                        self.monotonicity[name] = direction
                remove = set(proposal.get("remove_terms", []) or [])
                for index, term in enumerate(terms):
                    if _term_name(term) in remove:
                        coefficients[index] = 0.0

            self._project_monotonicity(coefficients, terms)
            adjusted_model = SymbolicModel(
                terms=terms,
                coefficients=list(coefficients),
                intercept=intercept,
                means=means,
                scales=scales,
                transform=self.output_transform,
                report={},
            )
            adjusted_audit = self._audit(adjusted_model, normalized_ratings, pairs)
            if adjusted_audit != audit:
                entry["post_reflection_audit"] = adjusted_audit

            history.append(entry)
            quality = self._quality(adjusted_audit)
            if best is None or quality > best[0]:
                best = (quality, list(coefficients), intercept, adjusted_audit)
            else:
                coefficients = [
                    0.0 if abs(value) < self.prune_threshold else value
                    for value in coefficients
                ]
                learning_rate *= 0.5

        _, coefficients, intercept, best_audit = best
        model = SymbolicModel(
            terms=terms,
            coefficients=coefficients,
            intercept=intercept,
            means=means,
            scales=scales,
            transform=self.output_transform,
            report={},
        )
        model.report = {
            "expression": model.expression(),
            "metric_names": metric_names,
            "num_ratings": len(ratings),
            "num_pairwise": len(pairs),
            "target_range": [target_min, target_max],
            "best_audit": best_audit,
            "reflection_history": history,
            "reflection_mode": self.reflection_mode,
            "monotonicity": self.monotonicity,
            "optimizer": "elastic_net_gradient_descent_with_bradley_terry_loss",
            "basis_degree": self.degree,
        }
        return model
