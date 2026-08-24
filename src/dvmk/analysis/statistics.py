"""Small dependency-free statistical utilities for benchmark reports."""

from __future__ import annotations

import math
import random
import statistics
from typing import Any


def _quantile(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    if not ordered:
        raise ValueError("Cannot compute a quantile of an empty sample")
    position = (len(ordered) - 1) * probability
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    fraction = position - lower
    return ordered[lower] * (1 - fraction) + ordered[upper] * fraction


def bootstrap_mean_interval(
    values: list[float],
    *,
    confidence: float = 0.95,
    samples: int = 1000,
    seed: int = 0,
) -> dict[str, Any]:
    numeric = [float(value) for value in values]
    if not numeric or any(not math.isfinite(value) for value in numeric):
        raise ValueError("Bootstrap values must be a non-empty finite sample")
    if not 0 < confidence < 1:
        raise ValueError("confidence must be in (0, 1)")
    if samples <= 0:
        raise ValueError("bootstrap samples must be positive")
    rng = random.Random(int(seed))
    bootstrapped = [
        sum(rng.choice(numeric) for _ in numeric) / len(numeric) for _ in range(samples)
    ]
    alpha = (1 - confidence) / 2
    return {
        "mean": sum(numeric) / len(numeric),
        "std": statistics.pstdev(numeric) if len(numeric) > 1 else 0.0,
        "ci_lower": _quantile(bootstrapped, alpha),
        "ci_upper": _quantile(bootstrapped, 1 - alpha),
        "confidence": confidence,
        "observations": len(numeric),
        "bootstrap_samples": samples,
    }
