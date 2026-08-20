"""Public contracts for distribution providers."""

from __future__ import annotations

import random
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class DistributionBatch:
    """A provider's in-memory records plus auditable provenance metadata."""

    records: list[dict[str, Any]]
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class BaseDistribution(ABC):
    """Base class for dataset adapters and distribution constructors."""

    name: str

    @abstractmethod
    def generate(
        self,
        *,
        rng: random.Random,
        context: dict[str, Any] | None = None,
    ) -> DistributionBatch:
        """Materialize records deterministically using ``rng``."""
        raise NotImplementedError
