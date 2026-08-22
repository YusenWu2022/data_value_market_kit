import math
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Optional

METRIC_LEVELS = frozenset({"dataset", "product", "sample", "group", "source", "window"})
FINE_GRAINED_LEVELS = frozenset({"sample", "group", "source", "window"})
SCORE_ARTIFACT_KEYS = frozenset(f"{level}_scores" for level in FINE_GRAINED_LEVELS)


@dataclass
class MetricResult:
    name: str
    value: float
    level: str
    modality: str
    dimension: str
    details: Dict[str, Any]
    artifacts: Dict[str, str]
    statistics: Dict[str, Any] = field(default_factory=dict)
    granularity_key: Optional[str] = None

    def __post_init__(self) -> None:
        self.value = float(self.value)
        if not math.isfinite(self.value):
            raise ValueError(f"MetricResult.value must be finite, got {self.value!r}")
        if not isinstance(self.level, str) or not self.level.strip():
            raise ValueError("MetricResult.level must be a non-empty string")
        if not isinstance(self.details, dict):
            raise TypeError("MetricResult.details must be a mapping")
        if not isinstance(self.artifacts, dict) or not all(
            isinstance(key, str) and isinstance(value, str)
            for key, value in self.artifacts.items()
        ):
            raise TypeError("MetricResult.artifacts must map string names to string paths")
        if not isinstance(self.statistics, dict):
            raise TypeError("MetricResult.statistics must be a mapping")

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class BaseMetric(ABC):
    name: str
    modality: str
    dimension: str

    @abstractmethod
    def compute(
        self,
        data: Any,
        metadata: Optional[Dict[str, Any]] = None,
        context: Optional[Dict[str, Any]] = None,
    ) -> MetricResult:
        raise NotImplementedError
