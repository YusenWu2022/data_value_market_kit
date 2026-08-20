from dvmk.evaluation.base import BaseMetric, MetricResult
from dvmk.evaluation.registry import register_metric


@register_metric("plugin.text.record_count")
class RecordCountMetric(BaseMetric):
    name = "plugin.text.record_count"
    modality = "text"
    dimension = "scale"

    def compute(self, data, metadata=None, context=None):
        return MetricResult(
            self.name,
            min(1.0, len(data) / 1000),
            "dataset",
            self.modality,
            self.dimension,
            {"count": len(data)},
            {},
        )
