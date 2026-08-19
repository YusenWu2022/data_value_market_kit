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
    from dvmk.evaluation.audio import metadata_quality as audio_metadata_quality  # noqa: F401
    from dvmk.evaluation.common import (  # noqa: F401
        cleanlab_issues,
        embedding_mmd,
        litellm_judge,
    )
    from dvmk.evaluation.image import metadata_quality as image_metadata_quality  # noqa: F401
    from dvmk.evaluation.multimodal import package_integrity  # noqa: F401
    from dvmk.evaluation.text import lexical_diversity  # noqa: F401

    # Keep the original minimal video metric for backward compatibility.
    # Concrete video metrics.
    from dvmk.evaluation.video import (
        cleanliness,  # noqa: F401
        format_probe,  # noqa: F401
        motion,  # noqa: F401
        motion_metadata,  # noqa: F401
        safety_privacy,  # noqa: F401
        segmentation,  # noqa: F401
        temporal_consistency,  # noqa: F401
    )
