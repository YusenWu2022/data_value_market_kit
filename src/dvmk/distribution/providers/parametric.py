"""Reproducible parametric tabular-distribution constructor."""

from __future__ import annotations

import math
import random
import uuid
from typing import Any

from dvmk.distribution.base import BaseDistribution, DistributionBatch
from dvmk.distribution.registry import register_distribution


def _require(spec: dict[str, Any], key: str) -> Any:
    if key not in spec:
        raise ValueError(f"Distribution '{spec.get('distribution')}' requires parameter '{key}'")
    return spec[key]


def _poisson(rng: random.Random, rate: float) -> int:
    if rate < 0:
        raise ValueError("Poisson rate must be non-negative")
    if rate == 0:
        return 0
    if rate >= 30:
        return max(0, round(rng.gauss(rate, math.sqrt(rate))))
    threshold = math.exp(-rate)
    product = 1.0
    count = 0
    while product > threshold:
        count += 1
        product *= rng.random()
    return count - 1


def _draw(spec: dict[str, Any], rng: random.Random, index: int) -> Any:
    kind = str(spec.get("distribution", spec.get("type", "constant"))).lower()
    if kind == "constant":
        return spec.get("value")
    if kind in {"categorical", "choice"}:
        values = _require(spec, "values")
        weights = spec.get("weights", spec.get("probabilities"))
        if not values:
            raise ValueError("Categorical values cannot be empty")
        return rng.choices(values, weights=weights, k=1)[0]
    if kind == "bernoulli":
        probability = float(spec.get("p", spec.get("probability", 0.5)))
        if not 0 <= probability <= 1:
            raise ValueError("Bernoulli probability must be in [0, 1]")
        return rng.random() < probability
    if kind == "uniform":
        return rng.uniform(float(spec.get("low", 0.0)), float(spec.get("high", 1.0)))
    if kind in {"randint", "integer_uniform"}:
        return rng.randint(int(_require(spec, "low")), int(_require(spec, "high")))
    if kind in {"normal", "gaussian"}:
        return rng.gauss(float(spec.get("mean", 0.0)), float(spec.get("std", 1.0)))
    if kind == "lognormal":
        return rng.lognormvariate(float(spec.get("mean", 0.0)), float(spec.get("sigma", 1.0)))
    if kind == "exponential":
        rate = float(spec.get("rate", 1.0))
        if rate <= 0:
            raise ValueError("Exponential rate must be positive")
        return rng.expovariate(rate)
    if kind == "beta":
        return rng.betavariate(float(_require(spec, "alpha")), float(_require(spec, "beta")))
    if kind == "gamma":
        return rng.gammavariate(float(_require(spec, "shape")), float(spec.get("scale", 1.0)))
    if kind == "triangular":
        return rng.triangular(
            float(spec.get("low", 0.0)),
            float(spec.get("high", 1.0)),
            float(spec["mode"]) if "mode" in spec else None,
        )
    if kind == "poisson":
        return _poisson(rng, float(spec.get("rate", spec.get("lambda", 1.0))))
    if kind == "sequence":
        return spec.get("start", 0) + index * spec.get("step", 1)
    if kind == "uuid":
        return str(uuid.UUID(int=rng.getrandbits(128), version=4))
    raise ValueError(f"Unsupported parametric distribution '{kind}'")


def _cholesky(matrix: list[list[float]]) -> list[list[float]]:
    size = len(matrix)
    if size == 0 or any(len(row) != size for row in matrix):
        raise ValueError("Covariance must be a non-empty square matrix")
    for i in range(size):
        for j in range(size):
            if not math.isclose(
                float(matrix[i][j]), float(matrix[j][i]), rel_tol=1e-9, abs_tol=1e-12
            ):
                raise ValueError("Covariance matrix must be symmetric")
    result = [[0.0] * size for _ in range(size)]
    for i in range(size):
        for j in range(i + 1):
            residual = float(matrix[i][j]) - sum(result[i][k] * result[j][k] for k in range(j))
            if i == j:
                if residual <= 0:
                    raise ValueError("Covariance matrix must be positive definite")
                result[i][j] = math.sqrt(residual)
            else:
                result[i][j] = residual / result[j][j]
    return result


def _apply_correlated_groups(
    rows: list[dict[str, Any]], groups: list[dict[str, Any]], rng: random.Random
) -> None:
    for group in groups:
        fields = list(group["fields"])
        means = [float(value) for value in group.get("means", [0.0] * len(fields))]
        if len(means) != len(fields):
            raise ValueError("Correlated-group means and fields must have the same length")
        factor = _cholesky(group["covariance"])
        if len(factor) != len(fields):
            raise ValueError("Correlated-group covariance dimension must match fields")
        for row in rows:
            independent = [rng.gauss(0.0, 1.0) for _ in fields]
            values = [
                means[i] + sum(factor[i][j] * independent[j] for j in range(i + 1))
                for i in range(len(fields))
            ]
            row.update(zip(fields, values))


def _apply_relationships(
    rows: list[dict[str, Any]], relationships: list[dict[str, Any]], rng: random.Random
) -> None:
    for relationship in relationships:
        target = relationship["target"]
        kind = relationship.get("type", "linear")
        weights = relationship.get("weights", {})
        bias = float(relationship.get("bias", 0.0))
        noise_std = float(relationship.get("noise_std", 0.0))
        for row in rows:
            score = bias + sum(
                float(row[field]) * float(weight) for field, weight in weights.items()
            )
            if noise_std:
                score += rng.gauss(0.0, noise_std)
            if kind == "linear":
                row[target] = score
            elif kind == "threshold":
                row[target] = (
                    relationship.get("positive", 1)
                    if score >= float(relationship.get("threshold", 0.0))
                    else relationship.get("negative", 0)
                )
            elif kind == "logistic":
                probability = 1.0 / (1.0 + math.exp(-max(-700.0, min(700.0, score))))
                row[target] = (
                    relationship.get("positive", 1)
                    if rng.random() < probability
                    else relationship.get("negative", 0)
                )
            else:
                raise ValueError(f"Unsupported relationship type '{kind}'")


@register_distribution("synthetic.parametric")
class ParametricDistribution(BaseDistribution):
    """Generate independent/correlated fields and optional target relationships."""

    name = "synthetic.parametric"

    def __init__(
        self,
        num_rows: int = 100,
        fields: dict[str, dict[str, Any]] | None = None,
        correlated_groups: list[dict[str, Any]] | None = None,
        relationships: list[dict[str, Any]] | None = None,
    ):
        if num_rows < 0:
            raise ValueError("num_rows must be non-negative")
        self.num_rows = num_rows
        self.fields = fields or {}
        self.correlated_groups = correlated_groups or []
        self.relationships = relationships or []

    def generate(
        self,
        *,
        rng: random.Random,
        context: dict[str, Any] | None = None,
    ) -> DistributionBatch:
        del context
        rows = [
            {field: _draw(spec, rng, index) for field, spec in self.fields.items()}
            for index in range(self.num_rows)
        ]
        _apply_correlated_groups(rows, self.correlated_groups, rng)
        _apply_relationships(rows, self.relationships, rng)
        return DistributionBatch(
            records=rows,
            metadata={
                "source_kind": "synthetic_constructor",
                "num_fields": len({key for row in rows for key in row}),
                "independent_fields": list(self.fields),
                "correlated_group_count": len(self.correlated_groups),
                "relationship_count": len(self.relationships),
            },
        )
