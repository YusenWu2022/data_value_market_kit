"""Registry for built-in and plugin distribution providers."""

from __future__ import annotations

from typing import Type

from .base import BaseDistribution

PROVIDER_REGISTRY: dict[str, Type[BaseDistribution]] = {}


def register_distribution(name: str):
    def wrapper(cls: Type[BaseDistribution]):
        PROVIDER_REGISTRY[name] = cls
        return cls

    return wrapper


def get_distribution(name: str) -> Type[BaseDistribution]:
    if name not in PROVIDER_REGISTRY:
        raise KeyError(
            f"Distribution provider '{name}' is not registered. "
            f"Registered: {sorted(PROVIDER_REGISTRY)}"
        )
    return PROVIDER_REGISTRY[name]


def import_builtin_distributions() -> None:
    from dvmk.distribution.providers import (
        huggingface_dataset,  # noqa: F401
        local_dataset,  # noqa: F401
        parametric,  # noqa: F401
        sklearn_dataset,  # noqa: F401
    )
