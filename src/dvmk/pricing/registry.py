from typing import Dict, Type
from .base import BaseMarketMechanism

MECHANISM_REGISTRY: Dict[str, Type[BaseMarketMechanism]] = {}


def register_mechanism(name: str):
    def wrapper(cls: Type[BaseMarketMechanism]):
        MECHANISM_REGISTRY[name] = cls
        return cls
    return wrapper


def get_mechanism(name: str) -> Type[BaseMarketMechanism]:
    if name not in MECHANISM_REGISTRY:
        raise KeyError(f"Mechanism '{name}' is not registered. Registered: {sorted(MECHANISM_REGISTRY)}")
    return MECHANISM_REGISTRY[name]


def import_builtin_mechanisms() -> None:
    from dvmk.pricing.mechanisms import second_price_market  # noqa: F401
