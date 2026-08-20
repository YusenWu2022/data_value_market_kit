"""Optional Hugging Face Datasets adapter."""

from __future__ import annotations

import random
from typing import Any

from dvmk.distribution.base import BaseDistribution, DistributionBatch
from dvmk.distribution.registry import register_distribution


def _json_safe(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if hasattr(value, "tolist"):
        return _json_safe(value.tolist())
    if hasattr(value, "path"):
        return str(value.path)
    return str(value)


@register_distribution("dataset.huggingface")
class HuggingFaceDatasetDistribution(BaseDistribution):
    """Load a Hub or local dataset through the optional ``datasets`` package."""

    name = "dataset.huggingface"

    def __init__(
        self,
        dataset: str,
        split: str = "train",
        config_name: str | None = None,
        revision: str | None = None,
        streaming: bool = False,
        max_records: int | None = None,
        data_files: Any = None,
        load_kwargs: dict[str, Any] | None = None,
    ):
        if max_records is not None and max_records < 0:
            raise ValueError("max_records must be non-negative")
        self.dataset = dataset
        self.split = split
        self.config_name = config_name
        self.revision = revision
        self.streaming = streaming
        self.max_records = max_records
        self.data_files = data_files
        self.load_kwargs = load_kwargs or {}

    def generate(
        self,
        *,
        rng: random.Random,
        context: dict[str, Any] | None = None,
    ) -> DistributionBatch:
        del rng, context
        try:
            from datasets import load_dataset
        except ImportError as exc:
            raise ImportError(
                "dataset.huggingface requires the optional dependency: "
                "python -m pip install 'data-value-market-kit[datasets]'"
            ) from exc
        kwargs = dict(self.load_kwargs)
        if self.revision is not None:
            kwargs["revision"] = self.revision
        if self.data_files is not None:
            kwargs["data_files"] = self.data_files
        dataset = load_dataset(
            self.dataset,
            self.config_name,
            split=self.split,
            streaming=self.streaming,
            **kwargs,
        )
        rows = []
        for index, row in enumerate(dataset):
            if self.max_records is not None and index >= self.max_records:
                break
            rows.append(_json_safe(dict(row)))
        return DistributionBatch(
            records=rows,
            metadata={
                "source_kind": "real_dataset",
                "catalog": "huggingface",
                "dataset": self.dataset,
                "config_name": self.config_name,
                "split": self.split,
                "revision": self.revision,
                "streaming": self.streaming,
            },
        )
