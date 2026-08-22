"""Small task-utility contract for LOO/Shapley/influence evaluation metrics."""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class TaskUtilityResult:
    value: float
    metrics: dict[str, float] = field(default_factory=dict)
    details: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.value = float(self.value)
        if not math.isfinite(self.value):
            raise ValueError(f"Task utility must be finite, got {self.value!r}")
        self.metrics = {str(key): float(value) for key, value in self.metrics.items()}
        if not all(math.isfinite(value) for value in self.metrics.values()):
            raise ValueError("Task utility metrics must contain only finite numbers")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "TaskUtilityResult":
        return cls(
            value=value["value"],
            metrics=value.get("metrics", {}),
            details=value.get("details", {}),
            warnings=value.get("warnings", []),
        )


class BaseTaskUtility(ABC):
    """Evaluate the downstream utility of one data subset.

    This is an Evaluation-internal helper, not a new DVMK pipeline layer.
    Contribution metrics can call it repeatedly for different subsets.
    """

    name: str

    @abstractmethod
    def evaluate(
        self,
        train_data: list[dict[str, Any]],
        evaluation_data: list[dict[str, Any]] | None = None,
        context: dict[str, Any] | None = None,
    ) -> TaskUtilityResult:
        raise NotImplementedError
