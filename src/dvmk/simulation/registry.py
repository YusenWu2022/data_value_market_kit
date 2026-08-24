"""Registry for simulation-only bidding strategies."""

from __future__ import annotations

from typing import Type

from .base import BaseBidStrategy

STRATEGY_REGISTRY: dict[str, Type[BaseBidStrategy]] = {}


def register_strategy(name: str):
    def wrapper(cls: Type[BaseBidStrategy]):
        STRATEGY_REGISTRY[str(name)] = cls
        return cls

    return wrapper


def get_strategy(name: str) -> Type[BaseBidStrategy]:
    if name not in STRATEGY_REGISTRY:
        raise KeyError(f"Strategy {name!r} is not registered. Registered: {sorted(STRATEGY_REGISTRY)}")
    return STRATEGY_REGISTRY[name]


def import_builtin_strategies() -> None:
    from . import strategies  # noqa: F401
