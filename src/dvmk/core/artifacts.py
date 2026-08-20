from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any

from .io import ensure_dir, write_json


class ArtifactStore:
    """Small local artifact writer used by all stages."""

    def __init__(self, root: str | Path):
        self.root = ensure_dir(root)

    def write_json(self, relative_path: str, obj: Any) -> str:
        if is_dataclass(obj):
            obj = asdict(obj)
        path = self.root / relative_path
        write_json(path, obj)
        return str(path)
