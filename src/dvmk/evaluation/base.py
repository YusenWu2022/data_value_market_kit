from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional


@dataclass
class MetricResult:
    name: str
    value: float
    level: str
    modality: str
    dimension: str
    details: Dict[str, Any]
    artifacts: Dict[str, str]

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
