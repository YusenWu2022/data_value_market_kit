from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from typing import Any, Dict, List


@dataclass
class Bid:
    buyer_id: str
    product_id: str
    bid_value: float
    quantity: float = 1.0
    constraints: Dict[str, Any] | None = None
    task_id: str | None = None
    metadata: Dict[str, Any] | None = None


@dataclass
class PricingResult:
    mechanism: str
    allocation: Dict[str, List[str]]
    payments: Dict[str, float]
    seller_revenue: Dict[str, float]
    welfare: float
    diagnostics: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class BaseMarketMechanism(ABC):
    name: str

    @abstractmethod
    def run(self, values, bids, supply, demand, market_context):
        raise NotImplementedError
