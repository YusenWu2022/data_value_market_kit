from dvmk.evaluation.base import BaseMetric, MetricResult
from dvmk.evaluation.registry import register_metric


@register_metric("image.metadata_quality")
class ImageMetadataQuality(BaseMetric):
    """A minimal image metric based on metadata completeness and resolution.

    Expected input records:
        {"id": "img1", "width": 1024, "height": 768, "format": "jpg"}
    """

    name = "image.metadata_quality"
    modality = "image"
    dimension = "format_validity"

    def __init__(self, min_width: int = 512, min_height: int = 512, allowed_formats=None):
        self.min_width = min_width
        self.min_height = min_height
        self.allowed_formats = set(allowed_formats or ["jpg", "jpeg", "png", "webp"])

    def compute(self, data, metadata=None, context=None):
        passed = 0.0
        for row in data:
            width = int(row.get("width", 0) or 0)
            height = int(row.get("height", 0) or 0)
            fmt = str(row.get("format", "")).lower().lstrip(".")
            checks = [width >= self.min_width, height >= self.min_height, fmt in self.allowed_formats]
            passed += sum(checks) / len(checks)
        score = passed / max(len(data), 1)
        return MetricResult(
            name=self.name,
            value=score,
            level="dataset",
            modality=self.modality,
            dimension=self.dimension,
            details={"num_records": len(data), "min_width": self.min_width, "min_height": self.min_height},
            artifacts={},
        )
