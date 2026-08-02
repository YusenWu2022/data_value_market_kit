
# 用途：在任意模态数据中，只要 manifest 里有 label 和 pred_probs，就可以计算 label issue rate 和平均 label quality。cleanlab 的开源库本身就是面向 messy real-world data/labels 的 data-centric AI 工具，适合作为这个 repo 的“标注准确性/标签可信度”扩展。


from __future__ import annotations

from statistics import mean
from typing import Any, Dict, List

from dvmk.core.deps import ensure_import
from dvmk.evaluation.base import BaseMetric, MetricResult
from dvmk.evaluation.registry import register_metric


@register_metric("common.cleanlab_label_quality")
class CleanlabLabelQualityMetric(BaseMetric):
    """Detect likely label issues from labels and predicted probabilities.

    Expected manifest fields:
        label: int or str
        pred_probs: list[float]

    The metric returns average label quality in [0, 1]. Higher is better.
    """

    name = "common.cleanlab_label_quality"
    modality = "common"
    dimension = "annotation_accuracy"

    def __init__(
        self,
        label_field: str = "label",
        pred_probs_field: str = "pred_probs",
        auto_install: bool = True,
    ):
        self.label_field = label_field
        self.pred_probs_field = pred_probs_field
        self.auto_install = auto_install

    def compute(
        self,
        data: List[Dict[str, Any]],
        metadata=None,
        context=None,
    ) -> MetricResult:
        np = ensure_import("numpy", "numpy", auto_install=self.auto_install)
        cleanlab_rank = ensure_import(
            "cleanlab.rank",
            "cleanlab",
            auto_install=self.auto_install,
        )
        cleanlab_filter = ensure_import(
            "cleanlab.filter",
            "cleanlab",
            auto_install=self.auto_install,
        )

        usable_rows = []
        labels = []
        pred_probs = []

        label_to_id = {}

        for row in data:
            if self.label_field not in row or self.pred_probs_field not in row:
                continue

            label = row[self.label_field]
            if label not in label_to_id:
                label_to_id[label] = len(label_to_id)

            probs = row[self.pred_probs_field]
            if not isinstance(probs, list) or not probs:
                continue

            usable_rows.append(row)
            labels.append(label_to_id[label])
            pred_probs.append([float(x) for x in probs])

        if not usable_rows:
            return MetricResult(
                name=self.name,
                value=0.0,
                level="dataset",
                modality=self.modality,
                dimension=self.dimension,
                details={
                    "status": "skipped",
                    "reason": "No rows contain both label and pred_probs.",
                    "required_fields": [self.label_field, self.pred_probs_field],
                },
                artifacts={},
            )

        y = np.asarray(labels)
        p = np.asarray(pred_probs, dtype=float)

        if p.ndim != 2 or p.shape[0] != len(y):
            raise ValueError("pred_probs must be a 2D array with one row per label.")

        # Normalize defensively in case probabilities are uncalibrated scores.
        row_sums = p.sum(axis=1, keepdims=True)
        row_sums[row_sums == 0] = 1.0
        p = p / row_sums

        get_scores = getattr(cleanlab_rank, "get_label_quality_scores")
        find_issues = getattr(cleanlab_filter, "find_label_issues")

        quality_scores = get_scores(labels=y, pred_probs=p)
        issue_indices = find_issues(
            labels=y,
            pred_probs=p,
            return_indices_ranked_by="self_confidence",
        )

        score = float(mean(float(x) for x in quality_scores))
        issue_rate = len(issue_indices) / max(len(usable_rows), 1)

        return MetricResult(
            name=self.name,
            value=round(score, 6),
            level="dataset",
            modality=self.modality,
            dimension=self.dimension,
            details={
                "num_rows": len(data),
                "num_usable_rows": len(usable_rows),
                "num_classes": len(label_to_id),
                "label_issue_rate": round(issue_rate, 6),
                "num_label_issues": int(len(issue_indices)),
                "worst_issue_indices_preview": [int(i) for i in issue_indices[:20]],
                "label_mapping": {str(k): v for k, v in label_to_id.items()},
            },
            artifacts={},
        )