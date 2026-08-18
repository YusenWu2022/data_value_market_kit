from dvmk.evaluation.base import BaseMetric, MetricResult
from dvmk.evaluation.registry import register_metric


@register_metric("plugin.text.avg_length")
class AverageTextLength(BaseMetric):
    name = "plugin.text.avg_length"
    modality = "text"
    dimension = "length"

    def __init__(self, text_field="text", normalize_by=100.0):
        self.text_field = text_field
        self.normalize_by = float(normalize_by)

    def compute(self, data, metadata=None, context=None):
        lengths = [
            len(str(row.get(self.text_field, "")).split())
            for row in data
            if row.get(self.text_field)
        ]
        avg = sum(lengths) / len(lengths) if lengths else 0.0
        score = min(1.0, avg / self.normalize_by)

        return MetricResult(
            name=self.name,
            value=round(score, 6),
            level="dataset",
            modality=self.modality,
            dimension=self.dimension,
            details={
                "num_rows": len(data),
                "num_usable_rows": len(lengths),
                "average_tokens": round(avg, 3),
                "normalize_by": self.normalize_by,
            },
            artifacts={},
        )
