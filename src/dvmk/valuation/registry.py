from typing import Dict, Type

from .base import BaseValuator

VALUATOR_REGISTRY: Dict[str, Type[BaseValuator]] = {}


def register_valuator(name: str):
    def wrapper(cls: Type[BaseValuator]):
        VALUATOR_REGISTRY[name] = cls
        return cls
    return wrapper


def get_valuator(name: str) -> Type[BaseValuator]:
    if name not in VALUATOR_REGISTRY:
        raise KeyError(f"Valuator '{name}' is not registered. Registered: {sorted(VALUATOR_REGISTRY)}")
    return VALUATOR_REGISTRY[name]


def import_builtin_valuators() -> None:
    from dvmk.valuation.value_functions import (
        distribution_preview,  # noqa: F401
        reflective_symbolic,  # noqa: F401
        weighted_user_task,  # noqa: F401
    )

