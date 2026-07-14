"""Video format validity based on ffprobe/OpenCV metadata."""

from __future__ import annotations

from statistics import mean

from dvmk.evaluation.base import BaseMetric, MetricResult
from dvmk.evaluation.registry import register_metric
from dvmk.evaluation.video.io_utils import get_video_metadata, sample_records


@register_metric("video.format_probe")
class VideoFormatProbe(BaseMetric):
    """Check whether videos satisfy basic training-ingestion requirements."""

    name = "video.format_probe"
    modality = "video"
    dimension = "format_validity"

    def __init__(
        self,
        min_width: int = 720,
        min_height: int = 480,
        min_fps: float = 20.0,
        min_duration_sec: float = 1.0,
        allowed_codecs: list[str] | None = None,
        require_audio: bool = False,
        max_items: int | None = None,
    ):
        self.min_width = min_width
        self.min_height = min_height
        self.min_fps = min_fps
        self.min_duration_sec = min_duration_sec
        self.allowed_codecs = {c.lower() for c in (allowed_codecs or [])}
        self.require_audio = require_audio
        self.max_items = max_items

    def compute(self, data, metadata=None, context=None):
        scores = []
        checked = []

        for row in sample_records(list(data), self.max_items):
            meta = get_video_metadata(row)

            checks = [
                1.0 if meta.get("openable", True) else 0.0,
                1.0 if meta.get("width", 0) >= self.min_width else 0.0,
                1.0 if meta.get("height", 0) >= self.min_height else 0.0,
                1.0 if meta.get("fps", 0.0) >= self.min_fps else 0.0,
                1.0 if meta.get("duration_sec", 0.0) >= self.min_duration_sec else 0.0,
            ]

            if self.allowed_codecs:
                codec = str(meta.get("codec", "")).lower()
                checks.append(1.0 if not codec or codec in self.allowed_codecs else 0.0)

            if self.require_audio:
                checks.append(1.0 if meta.get("has_audio", False) else 0.0)

            row_score = sum(checks) / max(len(checks), 1)
            scores.append(row_score)
            checked.append({"id": row.get("id"), "score": row_score, "metadata": meta})

        score = mean(scores) if scores else 0.0

        return MetricResult(
            name=self.name,
            value=round(score, 6),
            level="dataset",
            modality=self.modality,
            dimension=self.dimension,
            details={
                "num_records": len(data),
                "num_checked": len(scores),
                "min_width": self.min_width,
                "min_height": self.min_height,
                "min_fps": self.min_fps,
                "min_duration_sec": self.min_duration_sec,
                "checked_preview": checked[:5],
            },
            artifacts={},
        )