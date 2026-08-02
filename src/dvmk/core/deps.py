"""Dependency helpers for optional evaluation backends."""

from __future__ import annotations

import importlib
import importlib.util
import subprocess
import sys
from typing import Optional


def ensure_import(import_name: str, pip_name: Optional[str] = None, *, auto_install: bool = True):
    """Import a module, optionally installing it if it is missing.

    Args:
        import_name: Name used in import statements, e.g. "cv2".
        pip_name: Name used by pip, e.g. "opencv-python".
        auto_install: Whether to install the package automatically.

    Returns:
        Imported module object.
    """
    if importlib.util.find_spec(import_name) is None:
        if not auto_install:
            raise ImportError(
                f"Missing optional dependency '{import_name}'. Install it with: "
                f"python -m pip install {pip_name or import_name}"
            )
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", pip_name or import_name]
        )
    return importlib.import_module(import_name)


