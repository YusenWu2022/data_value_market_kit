from abc import ABC, abstractmethod
from dataclasses import dataclass, asdict
from typing import Any, Dict


@dataclass
class ValueResult:
    product_id: str
    user_id: str
    task_id: str
    value: float
    currency: str
    components: Dict[str, float]
    explanation: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class BaseValuator(ABC):
    name: str

    @abstractmethod
    def value(self, evaluation_vector, user_context, task_context, rights_bundle, cost_context):
        raise NotImplementedError
