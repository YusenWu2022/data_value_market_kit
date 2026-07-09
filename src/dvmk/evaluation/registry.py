from typing import Dict, Type
from .base import BaseMetric

METRIC_REGISTRY: Dict[str, Type[BaseMetric]] = {}


def register_metric(name: str):
    def wrapper(cls: Type[BaseMetric]):
        METRIC_REGISTRY[name] = cls
        return cls
    return wrapper


def get_metric(name: str) -> Type[BaseMetric]:
    if name not in METRIC_REGISTRY:
        raise KeyError(f"Metric '{name}' is not registered. Registered: {sorted(METRIC_REGISTRY)}")
    return METRIC_REGISTRY[name]


def import_builtin_metrics() -> None:
    # Import modules for registration side effects.
    from dvmk.evaluation.text import lexical_diversity  # noqa: F401
    from dvmk.evaluation.image import metadata_quality  # noqa: F401
    from dvmk.evaluation.audio import metadata_quality  # noqa: F401
    from dvmk.evaluation.video import motion_metadata  # noqa: F401
    from dvmk.evaluation.multimodal import package_integrity  # noqa: F401
