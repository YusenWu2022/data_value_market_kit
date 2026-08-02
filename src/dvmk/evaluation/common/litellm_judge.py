# 用途：对传统规则/小模型不容易覆盖的语义项做“抽样 LLM judge”，例如 caption 是否准确、数据说明是否完整、任务适配性、合规文本是否充分。2026 年一篇数据质量工具调研指出，很多工具对 LLM 的接入还主要停留在 rule creation workflow，而不是直接做数据验证；这里把 LLM judge 作为可配置 metric 接入，能形成一个比较有辨识度的功能。

from __future__ import annotations

import json
import re
from statistics import mean
from typing import Any, Dict, List

from dvmk.core.deps import ensure_import
from dvmk.evaluation.base import BaseMetric, MetricResult
from dvmk.evaluation.registry import register_metric


_SCORE_RE = re.compile(r"[-+]?\d*\.?\d+")


def _format_template(template: str, row: Dict[str, Any]) -> str:
    try:
        return template.format(**row)
    except KeyError as exc:
        missing = str(exc).strip("'")
        raise KeyError(f"Prompt template references missing field: {missing}") from exc


def _parse_score(text: str) -> float:
    """Parse a score from model output and normalize it into [0, 1]."""
    try:
        obj = json.loads(text)
        if isinstance(obj, dict) and "score" in obj:
            return max(0.0, min(1.0, float(obj["score"])))
    except Exception:
        pass

    m = _SCORE_RE.search(text)
    if not m:
        return 0.0

    value = float(m.group(0))
    if value > 1.0:
        value = value / 100.0 if value <= 100.0 else 1.0
    return max(0.0, min(1.0, value))


@register_metric("common.litellm_semantic_judge")
class LiteLLMSemanticJudgeMetric(BaseMetric):
    """LLM-as-judge metric with provider-agnostic LiteLLM backend.

    The prompt should instruct the model to return JSON like:
        {"score": 0.0-1.0, "reason": "..."}
    """

    name = "common.litellm_semantic_judge"
    modality = "common"
    dimension = "semantic_quality"

    def __init__(
        self,
        model: str,
        prompt_template: str,
        system_prompt: str = "You are a strict data quality evaluator. Return JSON only.",
        max_items: int = 20,
        temperature: float = 0.0,
        auto_install: bool = True,
    ):
        self.model = model
        self.prompt_template = prompt_template
        self.system_prompt = system_prompt
        self.max_items = int(max_items)
        self.temperature = float(temperature)
        self.auto_install = auto_install

    def compute(
        self,
        data: List[Dict[str, Any]],
        metadata=None,
        context=None,
    ) -> MetricResult:
        litellm = ensure_import("litellm", "litellm", auto_install=self.auto_install)
        completion = getattr(litellm, "completion")

        rows = list(data)[: self.max_items]
        scores = []
        judged = []

        for row in rows:
            user_prompt = _format_template(self.prompt_template, row)

            response = completion(
                model=self.model,
                messages=[
                    {"role": "system", "content": self.system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=self.temperature,
            )

            content = response["choices"][0]["message"]["content"]
            score = _parse_score(content)
            scores.append(score)
            judged.append({
                "id": row.get("id"),
                "score": round(score, 6),
                "raw_response": content[:1000],
            })

        value = mean(scores) if scores else 0.0

        return MetricResult(
            name=self.name,
            value=round(float(value), 6),
            level="dataset",
            modality=self.modality,
            dimension=self.dimension,
            details={
                "model": self.model,
                "num_rows": len(data),
                "num_judged": len(judged),
                "judged_preview": judged[:5],
            },
            artifacts={},
        )