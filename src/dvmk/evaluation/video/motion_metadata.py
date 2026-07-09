from dvmk.evaluation.base import BaseMetric, MetricResult
from dvmk.evaluation.registry import register_metric


@register_metric("video.motion_metadata")
class VideoMotionMetadata(BaseMetric):
    """A minimal video metric for clip usability and motion value.

    Expected input records:
        {"id": "v1", "duration_sec": 8.0, "fps": 30, "width": 1280, "height": 720, "motion_score": 0.6}

    The metric approximates whether a clip has enough duration, frame rate,
    resolution, and non-static motion to be useful for video model training.
    """

    name = "video.motion_metadata"
    modality = "video"
    dimension = "motion_value"

    def __init__(self, min_duration_sec: float = 2.0, min_fps: int = 20, min_pixels: int = 640 * 360):
        self.min_duration_sec = min_duration_sec
        self.min_fps = min_fps
        self.min_pixels = min_pixels

    def compute(self, data, metadata=None, context=None):
        total = 0.0
        for row in data:
            duration = float(row.get("duration_sec", 0.0) or 0.0)
            fps = float(row.get("fps", 0.0) or 0.0)
            pixels = int(row.get("width", 0) or 0) * int(row.get("height", 0) or 0)
            motion = float(row.get("motion_score", 0.0) or 0.0)
            duration_score = min(1.0, duration / self.min_duration_sec)
            fps_score = min(1.0, fps / self.min_fps)
            res_score = min(1.0, pixels / self.min_pixels)
            motion_score = max(0.0, min(1.0, motion))
            total += 0.25 * duration_score + 0.25 * fps_score + 0.25 * res_score + 0.25 * motion_score
        score = total / max(len(data), 1)
        return MetricResult(
            name=self.name,
            value=score,
            level="dataset",
            modality=self.modality,
            dimension=self.dimension,
            details={"num_records": len(data), "min_duration_sec": self.min_duration_sec, "min_fps": self.min_fps},
            artifacts={},
        )
