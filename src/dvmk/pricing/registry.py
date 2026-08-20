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
        raise KeyError(
            f"Mechanism '{name}' is not registered. "
            f"Registered: {sorted(MECHANISM_REGISTRY)}"
        )
    return MECHANISM_REGISTRY[name]


def import_builtin_mechanisms() -> None:
    # Import modules for registration side effects.
    from dvmk.pricing.mechanisms import (
        budget_procurement,  # noqa: F401
        contextual_bandit_posted_price,  # noqa: F401
        contribution_fairshare,  # noqa: F401
        core_selecting_auction,  # noqa: F401
        externality_vcg,  # noqa: F401
        first_pricing_auction,  # noqa: F401
        freshness_posted_price,  # noqa: F401
        mcafee_double_auction,  # noqa: F401
        menu_pricing,  # noqa: F401
        no_arbitrage_projection,  # noqa: F401
        posted_price,  # noqa: F401
        proportional_share_procurement,  # noqa: F401
        second_price_market,  # noqa: F401
        vcg,  # noqa: F401
    )
