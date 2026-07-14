"""Frame-to-frame temporal consistency metric."""

from __future__ import annotations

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


@register_metric("video.temporal.ssim_consistency")
class VideoTemporalSSIMConsistency(BaseMetric):
    """Estimate temporal smoothness with adjacent-frame SSIM."""

    name = "video.temporal.ssim_consistency"
    modality = "video"
    dimension = "temporal_consistency"

    def __init__(
        self,
        max_frames: int = 24,
        resize_width: int = 320,
        static_penalty: bool = True,
        static_motion_threshold: float = 0.002,
        max_items: int | None = 20,
    ):
        self.max_frames = max_frames
        self.resize_width = resize_width
        self.static_penalty = static_penalty
        self.static_motion_threshold = static_motion_threshold
        self.max_items = max_items

    def _score_file(self, path):
        cv2 = ensure_import("cv2", "opencv-python")
        np = ensure_import("numpy", "numpy")
        sk_metrics = ensure_import("skimage.metrics", "scikit-image")
        structural_similarity = getattr(sk_metrics, "structural_similarity")

        prev_gray = None
        ssim_values = []
        diff_values = []

        for _, frame in iter_sampled_frames(
            path,
            max_frames=self.max_frames,
            resize_width=self.resize_width,
        ):
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

            if prev_gray is not None:
                ssim_values.append(float(structural_similarity(prev_gray, gray, data_range=255)))
                diff_values.append(
                    float(np.mean(np.abs(gray.astype("float32") - prev_gray.astype("float32"))) / 255.0)
                )

            prev_gray = gray

        if not ssim_values:
            return 0.0, 0.0, 0.0

        temporal = clip01(mean(ssim_values))
        mean_diff = mean(diff_values) if diff_values else 0.0

        if self.static_penalty and mean_diff < self.static_motion_threshold:
            temporal *= 0.6

        return clip01(temporal), mean(ssim_values), mean_diff

    def compute(self, data, metadata=None, context=None):
        scores = []
        diagnostics = []

        for row in sample_records(list(data), self.max_items):
            path = resolve_video_path(row)

            if path is not None:
                try:
                    row_score, raw_ssim, mean_diff = self._score_file(path)
                    source = "skimage_ssim"
                except Exception as exc:
                    row_score = clip01(
                        safe_float(row.get("temporal_consistency"), row.get("motion_score", 0.0))
                    )
                    raw_ssim = None
                    mean_diff = None
                    source = f"fallback:{type(exc).__name__}"
            else:
                row_score = clip01(
                    safe_float(row.get("temporal_consistency"), row.get("motion_score", 0.0))
                )
                raw_ssim = None
                mean_diff = None
                source = "metadata"

            scores.append(row_score)
            diagnostics.append({
                "id": row.get("id"),
                "score": row_score,
                "raw_ssim": raw_ssim,
                "mean_diff": mean_diff,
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
                "diagnostics_preview": diagnostics[:10],
            },
            artifacts={},
        )