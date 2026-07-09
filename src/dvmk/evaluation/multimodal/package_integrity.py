from dvmk.evaluation.base import BaseMetric, MetricResult
from dvmk.evaluation.registry import register_metric


@register_metric("multimodal.package_integrity")
class MultimodalPackageIntegrity(BaseMetric):
    """A minimal multimodal package metric.

    Expected input records:
        {"id": "m1", "modalities": ["text", "image"], "metadata_complete": true}
    """

    name = "multimodal.package_integrity"
    modality = "multimodal"
    dimension = "structural_completeness"

    def __init__(self, required_modalities=None):
        self.required_modalities = set(required_modalities or ["text", "image", "audio", "video"])

    def compute(self, data, metadata=None, context=None):
        total = 0.0
        for row in data:
            modalities = set(row.get("modalities", []))
            coverage = len(modalities & self.required_modalities) / max(len(self.required_modalities), 1)
            meta = 1.0 if row.get("metadata_complete", False) else 0.0
            total += 0.7 * coverage + 0.3 * meta
        score = total / max(len(data), 1)
        return MetricResult(
            name=self.name,
            value=score,
            level="product",
            modality=self.modality,
            dimension=self.dimension,
            details={"num_records": len(data), "required_modalities": sorted(self.required_modalities)},
            artifacts={},
        )
