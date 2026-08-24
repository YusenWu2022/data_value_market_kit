"""Minimal stateful bidding-strategy protocol for research simulations."""

from __future__ import annotations

import random
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class StrategyDecision:
    bid_value: float
    state: dict[str, Any] = field(default_factory=dict)
    diagnostics: dict[str, Any] = field(default_factory=dict)
    quantity: float = 1.0
    constraints: dict[str, Any] | None = None
    metadata: dict[str, Any] | None = None


class BaseBidStrategy(ABC):
    """A bidder policy with explicit JSON-serializable state."""

    name: str
    state_scope: str = "product"

    @abstractmethod
    def decide(
        self,
        *,
        true_value: float,
        state: dict[str, Any],
        observation: dict[str, Any] | None,
        rng: random.Random,
        context: dict[str, Any],
    ) -> StrategyDecision:
        raise NotImplementedError

    def observe(
        self,
        *,
        state: dict[str, Any],
        observation: dict[str, Any],
        context: dict[str, Any],
    ) -> dict[str, Any]:
        """Update state after an outcome; stateless strategies keep it unchanged."""

        return dict(state)
