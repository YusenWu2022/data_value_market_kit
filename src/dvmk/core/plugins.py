"""Load local DVMK extension modules without modifying a core registry."""

from __future__ import annotations

import hashlib
import importlib.util
import sys
from pathlib import Path
from types import ModuleType


def load_plugin_file(path: str | Path) -> ModuleType:
    plugin_path = Path(path).resolve()
    if not plugin_path.is_file():
        raise FileNotFoundError(f"Plugin file does not exist: {plugin_path}")
    digest = hashlib.sha256(str(plugin_path).encode()).hexdigest()[:16]
    module_name = f"dvmk_local_plugin_{plugin_path.stem}_{digest}"
    spec = importlib.util.spec_from_file_location(module_name, plugin_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot create an import spec for plugin: {plugin_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(module_name, None)
        raise
    return module
