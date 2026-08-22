"""Conventions and safe writers for fine-grained evaluation scores."""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any, Iterable

from dvmk.core.io import ensure_dir, write_jsonl

from .base import FINE_GRAINED_LEVELS, SCORE_ARTIFACT_KEYS, MetricResult

LEVEL_ID_FIELDS = {
    "sample": "sample_id",
    "group": "group_id",
    "source": "source_id",
    "window": "window_id",
}


def _safe_name(value: str) -> str:
    name = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(value)).strip("._")
    if not name:
        raise ValueError(f"Cannot form a safe artifact name from {value!r}")
    return name


class MetricArtifactWriter:
    """Write score tables below one evaluation output directory.

    Score rows use a stable minimal contract: an identifier field determined
    by the level, a finite numeric ``score``, and any method-specific columns.
    Returned paths are relative to the evaluation output so the artifact
    directory remains portable.
    """

    def __init__(self, output_dir: str | Path, metric_name: str):
        self.output_dir = Path(output_dir).resolve()
        self.artifact_dir = ensure_dir(self.output_dir / "artifacts")
        self.metric_name = str(metric_name)

    def write_scores(
        self,
        rows: Iterable[dict[str, Any]],
        *,
        level: str,
        id_field: str | None = None,
        file_name: str | None = None,
    ) -> str:
        if level not in FINE_GRAINED_LEVELS:
            raise ValueError(
                f"Fine-grained score level must be one of {sorted(FINE_GRAINED_LEVELS)}, "
                f"got {level!r}"
            )
        identifier = id_field or LEVEL_ID_FIELDS[level]
        normalized = []
        seen_identifiers = set()
        for index, source_row in enumerate(rows):
            if not isinstance(source_row, dict):
                raise TypeError(f"Score row {index} must be a mapping")
            if identifier not in source_row:
                raise ValueError(f"Score row {index} is missing identifier field {identifier!r}")
            try:
                score = float(source_row["score"])
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"Score row {index} requires a numeric 'score'") from exc
            if not math.isfinite(score):
                raise ValueError(f"Score row {index} has non-finite score {score!r}")
            row = dict(source_row)
            row[identifier] = str(row[identifier])
            if row[identifier] in seen_identifiers:
                raise ValueError(
                    f"Score rows contain duplicate {identifier}={row[identifier]!r}"
                )
            seen_identifiers.add(row[identifier])
            row["score"] = score
            row.setdefault("metric_name", self.metric_name)
            row.setdefault("level", level)
            normalized.append(row)

        filename = file_name or f"{_safe_name(self.metric_name)}.{level}_scores.jsonl"
        path = self.artifact_dir / _safe_name(filename)
        write_jsonl(path, normalized)
        return path.relative_to(self.output_dir).as_posix()


def validate_score_artifacts(result: MetricResult, output_dir: str | Path) -> None:
    """Fail closed when a declared fine-grained score artifact is unavailable."""

    root = Path(output_dir).resolve()
    for key, declared_path in result.artifacts.items():
        if key not in SCORE_ARTIFACT_KEYS:
            continue
        expected_level = key.removesuffix("_scores")
        if result.level in FINE_GRAINED_LEVELS and result.level != expected_level:
            raise ValueError(
                f"Metric {result.name!r} has level {result.level!r} but declares {key!r}"
            )
        path = Path(declared_path)
        resolved = path.resolve() if path.is_absolute() else (root / path).resolve()
        if not resolved.is_relative_to(root):
            raise ValueError(
                f"Fine-grained artifact {declared_path!r} must stay below evaluation output {root}"
            )
        if not resolved.is_file():
            raise FileNotFoundError(
                f"Metric {result.name!r} declared missing fine-grained artifact {declared_path!r}"
            )
