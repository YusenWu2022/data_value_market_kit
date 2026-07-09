from dvmk.evaluation.base import BaseMetric, MetricResult
from dvmk.evaluation.registry import register_metric


@register_metric("audio.metadata_quality")
class AudioMetadataQuality(BaseMetric):
    """A minimal audio metric based on duration, sample rate, format, and channels.

    Expected input records:
        {"id": "a1", "duration_sec": 5.2, "sample_rate": 16000, "format": "wav", "channels": 1}
    """

    name = "audio.metadata_quality"
    modality = "audio"
    dimension = "format_validity"

    def __init__(self, min_sample_rate: int = 16000, min_duration_sec: float = 0.5, allowed_formats=None):
        self.min_sample_rate = min_sample_rate
        self.min_duration_sec = min_duration_sec
        self.allowed_formats = set(allowed_formats or ["wav", "flac", "mp3"])

    def compute(self, data, metadata=None, context=None):
        passed = 0.0
        for row in data:
            duration = float(row.get("duration_sec", 0.0) or 0.0)
            sample_rate = int(row.get("sample_rate", 0) or 0)
            fmt = str(row.get("format", "")).lower().lstrip(".")
            channels = int(row.get("channels", 0) or 0)
            checks = [duration >= self.min_duration_sec, sample_rate >= self.min_sample_rate, fmt in self.allowed_formats, channels >= 1]
            passed += sum(checks) / len(checks)
        score = passed / max(len(data), 1)
        return MetricResult(
            name=self.name,
            value=score,
            level="dataset",
            modality=self.modality,
            dimension=self.dimension,
            details={"num_records": len(data), "min_sample_rate": self.min_sample_rate},
            artifacts={},
        )
