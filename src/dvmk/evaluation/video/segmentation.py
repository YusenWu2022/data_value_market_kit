"""Scene/shot segmentation quality with PySceneDetect fallback."""

from __future__ import annotations

from statistics import mean

from dvmk.core.deps import ensure_import
from dvmk.evaluation.base import BaseMetric, MetricResult
from dvmk.evaluation.registry import register_metric
from dvmk.evaluation.video.io_utils import (
    clip01,
    resolve_video_path,
    safe_float,
    sample_records,
)


@register_metric("video.segmentation.pyscenedetect")
class VideoSceneSegmentationScore(BaseMetric):
    """Estimate clip segmentation quality."""

    name = "video.segmentation.pyscenedetect"
    modality = "video"
    dimension = "segmentation_quality"

    def __init__(
        self,
        target_scene_count: int = 1,
        max_reasonable_scenes: int = 4,
        detector_threshold: float = 27.0,
        max_items: int | None = 20,
        auto_install: bool = True,
    ):
        self.target_scene_count = target_scene_count
        self.max_reasonable_scenes = max_reasonable_scenes
        self.detector_threshold = detector_threshold
        self.max_items = max_items
        self.auto_install = auto_install

    def _score_file(self, video_path):
        scenedetect = ensure_import(
            "scenedetect",
            "scenedetect[opencv]",
            auto_install=self.auto_install,
        )
        detect = getattr(scenedetect, "detect")
        ContentDetector = getattr(scenedetect, "ContentDetector")

        scenes = detect(str(video_path), ContentDetector(threshold=self.detector_threshold))
        n_scenes = max(1, len(scenes))

        if n_scenes <= self.target_scene_count:
            return 1.0, n_scenes

        if n_scenes >= self.max_reasonable_scenes:
            return 0.0, n_scenes

        penalty = (n_scenes - self.target_scene_count) / max(
            self.max_reasonable_scenes - self.target_scene_count, 1
        )
        return clip01(1.0 - penalty), n_scenes

    def compute(self, data, metadata=None, context=None):
        scores = []
        diagnostics = []

        for row in sample_records(list(data), self.max_items):
            path = resolve_video_path(row)

            if path is not None:
                try:
                    row_score, n_scenes = self._score_file(path)
                    reason = "pyscenedetect"
                except Exception as exc:
                    row_score = safe_float(row.get("seg_score"), 0.0)
                    n_scenes = row.get("num_scenes")
                    reason = f"fallback:{type(exc).__name__}"
            else:
                if "seg_score" in row:
                    row_score = clip01(safe_float(row.get("seg_score"), 0.0))
                elif "num_scenes" in row:
                    n = max(1, int(safe_float(row.get("num_scenes"), 1)))
                    row_score = clip01(
                        1.0 - max(0, n - self.target_scene_count) / max(self.max_reasonable_scenes, 1)
                    )
                else:
                    duration = safe_float(row.get("duration_sec"), 0.0)
                    row_score = 1.0 if 2.0 <= duration <= 30.0 else max(0.0, min(duration / 2.0, 0.5))

                n_scenes = row.get("num_scenes")
                reason = "metadata"

            scores.append(row_score)
            diagnostics.append({
                "id": row.get("id"),
                "score": row_score,
                "num_scenes": n_scenes,
                "source": reason,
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