"""Lightweight video privacy risk screening."""

from __future__ import annotations

import re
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


PII_PATTERNS = [
    re.compile(r"\b\d{3}[- ]?\d{3}[- ]?\d{4}\b"),
    re.compile(r"\b\d{15,18}[0-9Xx]?\b"),
    re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
]


@register_metric("video.safety.privacy_cv")
class VideoPrivacyCVScore(BaseMetric):
    """Estimate privacy safety from face presence and manifest/OCR PII text."""

    name = "video.safety.privacy_cv"
    modality = "video"
    dimension = "safety_compliance"

    def __init__(
        self,
        face_risk_weight: float = 0.6,
        pii_risk_weight: float = 0.4,
        max_frames: int = 12,
        resize_width: int = 320,
        max_items: int | None = 20,
    ):
        self.face_risk_weight = face_risk_weight
        self.pii_risk_weight = pii_risk_weight
        self.max_frames = max_frames
        self.resize_width = resize_width
        self.max_items = max_items

    def _face_risk_file(self, path):
        cv2 = ensure_import("cv2", "opencv-python")

        cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        face_cascade = cv2.CascadeClassifier(cascade_path)

        if face_cascade.empty():
            return 0.0

        frames = 0
        frames_with_faces = 0

        for _, frame in iter_sampled_frames(
            path,
            max_frames=self.max_frames,
            resize_width=self.resize_width,
        ):
            frames += 1
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = face_cascade.detectMultiScale(
                gray,
                scaleFactor=1.1,
                minNeighbors=5,
                minSize=(24, 24),
            )

            if len(faces) > 0:
                frames_with_faces += 1

        return frames_with_faces / max(frames, 1)

    @staticmethod
    def _pii_risk_from_text(text: str) -> float:
        if not text:
            return 0.0
        return 1.0 if any(p.search(text) for p in PII_PATTERNS) else 0.0

    def compute(self, data, metadata=None, context=None):
        scores = []
        diagnostics = []

        for row in sample_records(list(data), self.max_items):
            path = resolve_video_path(row)

            if path is not None:
                try:
                    face_risk = self._face_risk_file(path)
                    source = "opencv_haar"
                except Exception as exc:
                    face_risk = safe_float(row.get("face_risk", 0.0))
                    source = f"fallback:{type(exc).__name__}"
            else:
                face_risk = safe_float(row.get("face_risk", 0.0))
                source = "metadata"

            pii_text = " ".join(
                str(row.get(k, ""))
                for k in ("ocr_text", "caption", "text", "transcript")
            )
            pii_risk = self._pii_risk_from_text(pii_text)

            risk = clip01(
                self.face_risk_weight * face_risk
                + self.pii_risk_weight * pii_risk
            )
            row_score = 1.0 - risk

            scores.append(row_score)
            diagnostics.append({
                "id": row.get("id"),
                "score": row_score,
                "face_risk": face_risk,
                "pii_risk": pii_risk,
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