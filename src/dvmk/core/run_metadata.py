"""Shared, JSON-serializable provenance for DVMK stage artifacts."""

from __future__ import annotations

import hashlib
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from dvmk import __version__


def file_sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_sha256(value: Any) -> str:
    """Hash JSON-like values without depending on mapping insertion order."""

    import json

    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def start_run(stage: str, config_path: str | Path, *, seed: int | None = None) -> dict[str, Any]:
    path = Path(config_path)
    return {
        "stage": str(stage),
        "run_id": str(uuid.uuid4()),
        "seed": seed,
        "dvmk_version": __version__,
        "config_path": str(path),
        "config_sha256": file_sha256(path),
        "started_at": datetime.now(timezone.utc).isoformat(),
        "_started_monotonic": time.monotonic(),
        "input_artifacts": [],
        "warnings": [],
    }


def add_input_artifact(metadata: dict[str, Any], path: str | Path, *, role: str) -> None:
    artifact_path = Path(path)
    entry: dict[str, Any] = {"role": str(role), "path": str(artifact_path)}
    if artifact_path.is_file():
        entry["sha256"] = file_sha256(artifact_path)
        entry["size_bytes"] = artifact_path.stat().st_size
    else:
        entry["status"] = "missing"
    metadata["input_artifacts"].append(entry)


def finish_run(
    metadata: dict[str, Any],
    *,
    warnings: Iterable[str] = (),
) -> dict[str, Any]:
    started = float(metadata.pop("_started_monotonic", time.monotonic()))
    all_warnings = list(metadata.get("warnings", []))
    all_warnings.extend(str(item) for item in warnings if str(item).strip())
    metadata["warnings"] = list(dict.fromkeys(all_warnings))
    metadata["completed_at"] = datetime.now(timezone.utc).isoformat()
    metadata["runtime_seconds"] = round(max(0.0, time.monotonic() - started), 6)
    return metadata
