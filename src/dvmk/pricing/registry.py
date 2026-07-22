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
    from dvmk.pricing.mechanisms import posted_price  # noqa: F401
    from dvmk.pricing.mechanisms import first_price_auction  # noqa: F401
    from dvmk.pricing.mechanisms import second_price_market  # noqa: F401
    from dvmk.pricing.mechanisms import vcg  # noqa: F401
    from dvmk.pricing.mechanisms import mcafee_double_auction  # noqa: F401
    from dvmk.pricing.mechanisms import menu_pricing  # noqa: F401

    from dvmk.pricing.mechanisms import externality_vcg  # noqa: F401
    from dvmk.pricing.mechanisms import budget_procurement  # noqa: F401
    from dvmk.pricing.mechanisms import contribution_fairshare  # noqa: F401
    from dvmk.pricing.mechanisms import no_arbitrage_projection  # noqa: F401
    from dvmk.pricing.mechanisms import freshness_posted_price  # noqa: F401