"""Basic no-reference video cleanliness metrics."""

from __future__ import annotations

from statistics import mean

from dvmk.core.deps import ensure_import
from dvmk.evaluation.base import BaseMetric, MetricResult
from dvmk.evaluation.registry import register_metric
from dvmk.evaluation.video.io_utils import (
    clip01,
    iter_sampled_frames,
    resolve_video_path,
    safe_float,
    sample_records,
)


@register_metric("video.cleanliness.basic_cv")
class VideoBasicCleanliness(BaseMetric):
    """Score blur, black frames, and freeze/repetition using OpenCV."""

    name = "video.cleanliness.basic_cv"
    modality = "video"
    dimension = "cleanliness"

    def __init__(
        self,
        blur_laplacian_threshold: float = 80.0,
        black_mean_threshold: float = 8.0,
        black_std_threshold: float = 5.0,
        freeze_diff_threshold: float = 0.003,
        max_frames: int = 32,
        resize_width: int = 320,
        max_items: int | None = 20,
    ):
        self.blur_laplacian_threshold = blur_laplacian_threshold
        self.black_mean_threshold = black_mean_threshold
        self.black_std_threshold = black_std_threshold
        self.freeze_diff_threshold = freeze_diff_threshold
        self.max_frames = max_frames
        self.resize_width = resize_width
        self.max_items = max_items

    def _score_file(self, path):
        cv2 = ensure_import("cv2", "opencv-python")
        np = ensure_import("numpy", "numpy")

        blur_scores = []
        black_flags = []
        freeze_flags = []
        prev_gray = None

        for _, frame in iter_sampled_frames(
            path,
            max_frames=self.max_frames,
            resize_width=self.resize_width,
        ):
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

            lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
            blur_scores.append(clip01(lap_var / self.blur_laplacian_threshold))

            black_flags.append(
                1.0
                if float(gray.mean()) < self.black_mean_threshold
                and float(gray.std()) < self.black_std_threshold
                else 0.0
            )

            if prev_gray is not None:
                diff = float(
                    np.mean(np.abs(gray.astype("float32") - prev_gray.astype("float32"))) / 255.0
                )
                freeze_flags.append(1.0 if diff < self.freeze_diff_threshold else 0.0)

            prev_gray = gray

        if not blur_scores:
            return 0.0, {}

        blur_score = mean(blur_scores)
        black_ratio = mean(black_flags) if black_flags else 0.0
        freeze_ratio = mean(freeze_flags) if freeze_flags else 0.0

        score = clip01(
            0.45 * blur_score
            + 0.30 * (1.0 - black_ratio)
            + 0.25 * (1.0 - freeze_ratio)
        )

        return score, {
            "blur_score": blur_score,
            "black_ratio": black_ratio,
            "freeze_ratio": freeze_ratio,
        }

    def compute(self, data, metadata=None, context=None):
        scores = []
        diagnostics = []

        for row in sample_records(list(data), self.max_items):
            path = resolve_video_path(row)

            if path is not None:
                try:
                    row_score, parts = self._score_file(path)
                    source = "opencv_cv"
                except Exception as exc:
                    row_score = clip01(safe_float(row.get("cleanliness"), row.get("visual_quality", 0.0)))
                    parts = {}
                    source = f"fallback:{type(exc).__name__}"
            else:
                row_score = clip01(safe_float(row.get("cleanliness"), row.get("visual_quality", 0.0)))
                if row_score == 0.0 and all(k in row for k in ("width", "height", "fps")):
                    row_score = 1.0
                parts = {}
                source = "metadata"

            scores.append(row_score)
            diagnostics.append({
                "id": row.get("id"),
                "score": row_score,
                "source": source,
                **parts,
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