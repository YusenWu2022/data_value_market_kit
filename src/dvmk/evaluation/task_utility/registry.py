"""Registry and configuration builder for Evaluation task utilities."""

from __future__ import annotations

from typing import Any, Type

from .base import BaseTaskUtility

TASK_UTILITY_REGISTRY: dict[str, Type[BaseTaskUtility]] = {}


def register_task_utility(name: str):
    def wrapper(cls: Type[BaseTaskUtility]):
        TASK_UTILITY_REGISTRY[name] = cls
        return cls

    return wrapper


def get_task_utility(name: str) -> Type[BaseTaskUtility]:
    if name not in TASK_UTILITY_REGISTRY:
        raise KeyError(
            f"Task utility {name!r} is not registered. "
            f"Registered: {sorted(TASK_UTILITY_REGISTRY)}"
        )
    return TASK_UTILITY_REGISTRY[name]


def import_builtin_task_utilities() -> None:
    from . import sklearn_tasks  # noqa: F401


def build_task_utility(spec: dict[str, Any]) -> tuple[BaseTaskUtility, dict[str, Any]]:
    import_builtin_task_utilities()
    if not isinstance(spec, dict) or not spec.get("name"):
        raise ValueError("task_utility must be a mapping with a non-empty 'name'")
    params = spec.get("params", {}) or {}
    if not isinstance(params, dict):
        raise TypeError("task_utility.params must be a mapping")
    utility_cls = get_task_utility(str(spec["name"]))
    return utility_cls(**params), {"name": str(spec["name"]), "params": params}
