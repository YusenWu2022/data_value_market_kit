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

    # Keep the original minimal video metric for backward compatibility.
    from dvmk.evaluation.video import motion_metadata  # noqa: F401

    # Concrete video metrics.
    from dvmk.evaluation.video import format_probe  # noqa: F401
    from dvmk.evaluation.video import segmentation  # noqa: F401
    from dvmk.evaluation.video import motion  # noqa: F401
    from dvmk.evaluation.video import temporal_consistency  # noqa: F401
    from dvmk.evaluation.video import cleanliness  # noqa: F401
    from dvmk.evaluation.video import safety_privacy  # noqa: F401

    from dvmk.evaluation.multimodal import package_integrity  # noqa: F401

    from dvmk.evaluation.common import cleanlab_issues  # noqa: F401
