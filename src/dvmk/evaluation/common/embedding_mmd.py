# 用途：数据买方只能看到供应商 preview sample 时，用 embedding 分布距离估计该供应商数据和目标/参考分布的接近程度。这个功能直接对应“不是只估离散 dataset，而是估供应商背后的 distribution”的市场场景；Data Distribution Valuation 也明确提出买方可能只观察 preview sample，并用 MMD-based valuation 比较不同供应商分布。

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from dvmk.core.deps import ensure_import
from dvmk.evaluation.base import BaseMetric, MetricResult
from dvmk.evaluation.registry import register_metric


def _load_embeddings_from_jsonl(path: str | Path, field: str) -> list[list[float]]:
    rows = []
    with Path(path).open("r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                row = json.loads(line)
                if field in row:
                    rows.append([float(x) for x in row[field]])
    return rows


@register_metric("common.embedding_mmd_preview")
class EmbeddingMMDPreviewMetric(BaseMetric):
    """Compare preview-sample embeddings against a reference distribution.

    Score = exp(-gamma * MMD^2), so higher means closer to the reference.
    """

    name = "common.embedding_mmd_preview"
    modality = "common"
    dimension = "distribution_fit"

    def __init__(
        self,
        embedding_field: str = "embedding",
        reference_path: str | None = None,
        reference_embedding_field: str = "embedding",
        kernel_gamma: float | str = "median",
        score_gamma: float = 1.0,
        max_samples: int = 2000,
        auto_install: bool = True,
    ):
        self.embedding_field = embedding_field
        self.reference_path = reference_path
        self.reference_embedding_field = reference_embedding_field
        self.kernel_gamma = kernel_gamma
        self.score_gamma = float(score_gamma)
        self.max_samples = int(max_samples)
        self.auto_install = auto_install

    @staticmethod
    def _mmd2(np, pairwise_kernels, x, y, gamma: float) -> float:
        kxx = pairwise_kernels(x, x, metric="rbf", gamma=gamma)
        kyy = pairwise_kernels(y, y, metric="rbf", gamma=gamma)
        kxy = pairwise_kernels(x, y, metric="rbf", gamma=gamma)
        return float(kxx.mean() + kyy.mean() - 2.0 * kxy.mean())

    @staticmethod
    def _median_gamma(np, z) -> float:
        # Median heuristic: gamma = 1 / (2 * median_dist^2)
        diffs = z[:, None, :] - z[None, :, :]
        d2 = np.sum(diffs * diffs, axis=-1)
        vals = d2[d2 > 0]
        if vals.size == 0:
            return 1.0
        med = float(np.median(vals))
        return 1.0 / max(2.0 * med, 1e-12)

    def compute(
        self,
        data: List[Dict[str, Any]],
        metadata=None,
        context=None,
    ) -> MetricResult:
        np = ensure_import("numpy", "numpy", auto_install=self.auto_install)
        sk_metrics = ensure_import(
            "sklearn.metrics.pairwise",
            "scikit-learn",
            auto_install=self.auto_install,
        )
        pairwise_kernels = getattr(sk_metrics, "pairwise_kernels")

        if self.reference_path is None:
            raise ValueError("common.embedding_mmd_preview requires params.reference_path")

        x_rows = [
            [float(v) for v in row[self.embedding_field]]
            for row in data
            if self.embedding_field in row
        ]
        y_rows = _load_embeddings_from_jsonl(
            self.reference_path,
            self.reference_embedding_field,
        )

        x_rows = x_rows[: self.max_samples]
        y_rows = y_rows[: self.max_samples]

        if not x_rows or not y_rows:
            return MetricResult(
                name=self.name,
                value=0.0,
                level="dataset",
                modality=self.modality,
                dimension=self.dimension,
                details={
                    "status": "skipped",
                    "reason": "Missing preview or reference embeddings.",
                    "num_preview": len(x_rows),
                    "num_reference": len(y_rows),
                },
                artifacts={},
            )

        x = np.asarray(x_rows, dtype=float)
        y = np.asarray(y_rows, dtype=float)

        if x.ndim != 2 or y.ndim != 2 or x.shape[1] != y.shape[1]:
            raise ValueError(
                f"Embedding shapes must be 2D with same dimension, got {x.shape} and {y.shape}"
            )

        z = np.vstack([x, y])
        gamma = self._median_gamma(np, z) if self.kernel_gamma == "median" else float(self.kernel_gamma)

        mmd2 = max(0.0, self._mmd2(np, pairwise_kernels, x, y, gamma))
        score = float(np.exp(-self.score_gamma * mmd2))

        return MetricResult(
            name=self.name,
            value=round(score, 6),
            level="dataset",
            modality=self.modality,
            dimension=self.dimension,
            details={
                "mmd2": round(mmd2, 8),
                "kernel": "rbf",
                "kernel_gamma": gamma,
                "score_gamma": self.score_gamma,
                "num_preview": int(x.shape[0]),
                "num_reference": int(y.shape[0]),
                "embedding_dim": int(x.shape[1]),
            },
            artifacts={},
        )