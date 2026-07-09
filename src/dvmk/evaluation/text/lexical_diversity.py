from collections import Counter
from dvmk.evaluation.base import BaseMetric, MetricResult
from dvmk.evaluation.registry import register_metric


@register_metric("text.lexical_diversity")
class TextLexicalDiversity(BaseMetric):
    """A minimal text metric that measures token variety in JSONL text records.

    Expected input records:
        {"id": "t1", "text": "some text here"}

    The score is the type-token ratio with a length-aware smoothing factor.
    It is intentionally simple and dependency-free.
    """

    name = "text.lexical_diversity"
    modality = "text"
    dimension = "diversity"

    def __init__(self, text_field: str = "text", min_tokens: int = 1):
        self.text_field = text_field
        self.min_tokens = min_tokens

    def compute(self, data, metadata=None, context=None):
        tokens = []
        valid_records = 0
        for row in data:
            text = str(row.get(self.text_field, ""))
            row_tokens = [t.lower() for t in text.split() if t.strip()]
            if len(row_tokens) >= self.min_tokens:
                valid_records += 1
                tokens.extend(row_tokens)
        if not tokens:
            score = 0.0
        else:
            type_token = len(set(tokens)) / len(tokens)
            coverage = valid_records / max(len(data), 1)
            score = max(0.0, min(1.0, type_token * 0.7 + coverage * 0.3))
        return MetricResult(
            name=self.name,
            value=score,
            level="dataset",
            modality=self.modality,
            dimension=self.dimension,
            details={"num_records": len(data), "num_tokens": len(tokens), "unique_tokens": len(set(tokens))},
            artifacts={},
        )
