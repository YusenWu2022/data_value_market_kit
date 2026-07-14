"""Motion strength and target-motion suitability using OpenCV optical flow."""

from __future__ import annotations

import math
from statistics import mean

from dvmk.core.deps import ensure_import
from dvmk.evaluation.base import BaseMetric, MetricResult
from dvmk.evaluation.registry import register_metric
from dvmk.evaluation.video.io_utils import (
    iter_sampled_frames,
    resolve_video_path,
    safe_float,
    sample_records,
    clip01,
)


@register_metric("video.motion.optical_flow")
class VideoOpticalFlowMotionScore(BaseMetric):
    """Compute motion suitability with Farneback dense optical flow."""

    name = "video.motion.optical_flow"
    modality = "video"
    dimension = "motion_value"

    def __init__(
        self,
        target_motion: float = 0.45,
        sigma: float = 0.25,
        max_frames: int = 24,
        resize_width: int = 320,
        max_items: int | None = 20,
    ):
        self.target_motion = target_motion
        self.sigma = sigma
        self.max_frames = max_frames
        self.resize_width = resize_width
        self.max_items = max_items

    def _score_file(self, path):
        cv2 = ensure_import("cv2", "opencv-python")
        np = ensure_import("numpy", "numpy")

        prev_gray = None
        magnitudes = []

        for _, frame in iter_sampled_frames(
            path,
            max_frames=self.max_frames,
            resize_width=self.resize_width,
        ):
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

            if prev_gray is not None:
                flow = cv2.calcOpticalFlowFarneback(
                    prev_gray,
                    gray,
                    None,
                    pyr_scale=0.5,
                    levels=3,
                    winsize=15,
                    iterations=3,
                    poly_n=5,
                    poly_sigma=1.2,
                    flags=0,
                )
                mag, _ = cv2.cartToPolar(flow[..., 0], flow[..., 1])
                normalized_mag = float(np.mean(mag)) / max(float(self.resize_width), 1.0)
                magnitudes.append(normalized_mag)

            prev_gray = gray

        raw_motion = float(mean(magnitudes)) if magnitudes else 0.0
        score = math.exp(-((raw_motion - self.target_motion) ** 2) / (2 * self.sigma ** 2))

        return clip01(score), raw_motion

    def compute(self, data, metadata=None, context=None):
        scores = []
        raw_values = []
        diagnostics = []

        for row in sample_records(list(data), self.max_items):
            path = resolve_video_path(row)

            if path is not None:
                try:
                    row_score, raw_motion = self._score_file(path)
                    source = "opencv_farneback"
                except Exception as exc:
                    raw_motion = safe_float(row.get("motion_score"), 0.0)
                    row_score = clip01(raw_motion)
                    source = f"fallback:{type(exc).__name__}"
            else:
                raw_motion = safe_float(row.get("motion_score"), 0.0)
                row_score = clip01(raw_motion)
                source = "metadata"

            scores.append(row_score)
            raw_values.append(raw_motion)
            diagnostics.append({
                "id": row.get("id"),
                "score": row_score,
                "raw_motion": raw_motion,
                "source": source,
            })

        score = mean(scores) if scores else 0.0

        return MetricResult(
            name=self.name,
            value=round(score, 6),
            level="dataset",
            modality=self.modality,
            dimension=self.dimension,
            details={
                "num_checked": len(scores),
                "mean_raw_motion": round(mean(raw_values), 6) if raw_values else 0.0,
                "target_motion": self.target_motion,
                "sigma": self.sigma,
                "diagnostics_preview": diagnostics[:10],
            },
            artifacts={},
        )