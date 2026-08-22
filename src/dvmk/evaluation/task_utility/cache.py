"""Content-addressed JSON cache for repeated coalition/task evaluation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from dvmk.core.io import ensure_dir, write_json
from dvmk.core.run_metadata import canonical_sha256

from .base import BaseTaskUtility, TaskUtilityResult


class FileTaskUtilityCache:
    def __init__(self, root: str | Path):
        self.root = ensure_dir(root)
        self.hits = 0
        self.misses = 0

    def key(
        self,
        *,
        utility_spec: dict[str, Any],
        train_data: list[dict[str, Any]],
        evaluation_data: list[dict[str, Any]] | None,
        context: dict[str, Any] | None,
    ) -> str:
        return canonical_sha256(
            {
                "cache_schema": "dvmk.task_utility_cache/v1",
                "utility": utility_spec,
                "train_data": train_data,
                "evaluation_data": evaluation_data,
                "context": context or {},
            }
        )

    def _path(self, key: str) -> Path:
        return self.root / key[:2] / f"{key}.json"

    def get(self, key: str) -> TaskUtilityResult | None:
        path = self._path(key)
        if not path.is_file():
            self.misses += 1
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            if payload.get("schema_version") != "dvmk.task_utility_cache/v1":
                raise ValueError("unsupported cache schema")
            if payload.get("key") != key:
                raise ValueError("cache key mismatch")
            result = TaskUtilityResult.from_dict(payload["result"])
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise ValueError(f"Invalid task-utility cache entry {path}: {exc}") from exc
        self.hits += 1
        result.details = {**result.details, "cache_hit": True, "cache_key": key}
        return result

    def put(self, key: str, result: TaskUtilityResult) -> None:
        path = self._path(key)
        write_json(
            path,
            {
                "schema_version": "dvmk.task_utility_cache/v1",
                "key": key,
                "result": result.to_dict(),
            },
        )

    def diagnostics(self) -> dict[str, Any]:
        return {"root": str(self.root), "hits": self.hits, "misses": self.misses}


class CachedTaskUtility(BaseTaskUtility):
    def __init__(
        self,
        utility: BaseTaskUtility,
        utility_spec: dict[str, Any],
        cache: FileTaskUtilityCache,
    ):
        self.utility = utility
        self.utility_spec = utility_spec
        self.cache = cache
        self.name = utility.name

    def evaluate(
        self,
        train_data: list[dict[str, Any]],
        evaluation_data: list[dict[str, Any]] | None = None,
        context: dict[str, Any] | None = None,
    ) -> TaskUtilityResult:
        key = self.cache.key(
            utility_spec=self.utility_spec,
            train_data=train_data,
            evaluation_data=evaluation_data,
            context=context,
        )
        cached = self.cache.get(key)
        if cached is not None:
            return cached
        result = self.utility.evaluate(train_data, evaluation_data, context)
        result.details = {**result.details, "cache_hit": False, "cache_key": key}
        self.cache.put(key, result)
        return result
