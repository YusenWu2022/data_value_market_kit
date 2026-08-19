"""Optional scikit-learn toy/OpenML adapters and sample generators."""

from __future__ import annotations

import random
from typing import Any, Callable

from dvmk.distribution.base import BaseDistribution, DistributionBatch
from dvmk.distribution.registry import register_distribution


def _require_sklearn():
    try:
        import sklearn.datasets as datasets
    except ImportError as exc:
        raise ImportError(
            "This provider requires scikit-learn: "
            "python -m pip install 'data-value-market-kit[dataops]'"
        ) from exc
    return datasets


def _safe(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if hasattr(value, "item"):
        try:
            return _safe(value.item())
        except ValueError:
            pass
    if hasattr(value, "tolist"):
        return _safe(value.tolist())
    if isinstance(value, dict):
        return {str(key): _safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_safe(item) for item in value]
    return str(value)


def _matrix_to_records(
    data: Any,
    target: Any,
    feature_names: list[str] | None,
    target_field: str,
    max_records: int | None,
) -> list[dict[str, Any]]:
    if hasattr(data, "toarray"):
        data = data.toarray()
    rows = data.tolist() if hasattr(data, "tolist") else list(data)
    targets = target.tolist() if hasattr(target, "tolist") else list(target)
    names = feature_names or [f"feature_{index}" for index in range(len(rows[0]) if rows else 0)]
    records = []
    for index, features in enumerate(rows):
        if max_records is not None and index >= max_records:
            break
        if not isinstance(features, (list, tuple)):
            features = [features]
        row = {str(name): _safe(value) for name, value in zip(names, features)}
        row[target_field] = _safe(targets[index])
        records.append(row)
    return records


@register_distribution("dataset.sklearn")
class SklearnDatasetDistribution(BaseDistribution):
    """Load bundled sklearn datasets or an OpenML dataset by name/id."""

    name = "dataset.sklearn"
    _LOADERS = {
        "iris": "load_iris",
        "wine": "load_wine",
        "breast_cancer": "load_breast_cancer",
        "digits": "load_digits",
        "diabetes": "load_diabetes",
        "linnerud": "load_linnerud",
    }

    def __init__(
        self,
        dataset: str = "iris",
        openml_name: str | None = None,
        openml_data_id: int | None = None,
        version: str | int = "active",
        target_field: str = "target",
        max_records: int | None = None,
        fetch_kwargs: dict[str, Any] | None = None,
    ):
        if max_records is not None and max_records < 0:
            raise ValueError("max_records must be non-negative")
        self.dataset = dataset
        self.openml_name = openml_name
        self.openml_data_id = openml_data_id
        self.version = version
        self.target_field = target_field
        self.max_records = max_records
        self.fetch_kwargs = fetch_kwargs or {}

    def generate(
        self,
        *,
        rng: random.Random,
        context: dict[str, Any] | None = None,
    ) -> DistributionBatch:
        del rng, context
        datasets = _require_sklearn()
        if (
            self.openml_name is not None
            or self.openml_data_id is not None
            or self.dataset == "openml"
        ):
            bunch = datasets.fetch_openml(
                name=self.openml_name,
                data_id=self.openml_data_id,
                version=self.version,
                as_frame=False,
                **self.fetch_kwargs,
            )
            catalog = "openml"
            identity = self.openml_name or self.openml_data_id
        else:
            if self.dataset not in self._LOADERS:
                raise ValueError(
                    f"Unsupported sklearn dataset '{self.dataset}'. "
                    f"Use one of {sorted(self._LOADERS)} or dataset='openml'."
                )
            loader: Callable[..., Any] = getattr(datasets, self._LOADERS[self.dataset])
            bunch = loader()
            catalog = "sklearn"
            identity = self.dataset
        feature_names = [str(name) for name in getattr(bunch, "feature_names", [])] or None
        records = _matrix_to_records(
            bunch.data,
            bunch.target,
            feature_names,
            self.target_field,
            self.max_records,
        )
        return DistributionBatch(
            records=records,
            metadata={
                "source_kind": "real_dataset",
                "catalog": catalog,
                "dataset": identity,
                "target_field": self.target_field,
                "feature_names": feature_names,
            },
        )


@register_distribution("synthetic.sklearn")
class SklearnGeneratorDistribution(BaseDistribution):
    """Expose sklearn's common classification/regression/cluster generators."""

    name = "synthetic.sklearn"
    _GENERATORS = {
        "classification": "make_classification",
        "regression": "make_regression",
        "blobs": "make_blobs",
        "moons": "make_moons",
        "circles": "make_circles",
    }

    def __init__(
        self,
        generator: str = "classification",
        params: dict[str, Any] | None = None,
        feature_prefix: str = "feature_",
        target_field: str = "target",
    ):
        if generator not in self._GENERATORS:
            raise ValueError(
                f"Unsupported sklearn generator '{generator}'; use {sorted(self._GENERATORS)}"
            )
        self.generator = generator
        self.params = params or {}
        self.feature_prefix = feature_prefix
        self.target_field = target_field

    def generate(
        self,
        *,
        rng: random.Random,
        context: dict[str, Any] | None = None,
    ) -> DistributionBatch:
        del context
        datasets = _require_sklearn()
        params = dict(self.params)
        params.setdefault("random_state", rng.randrange(0, 2**32 - 1))
        generator = getattr(datasets, self._GENERATORS[self.generator])
        features, target = generator(**params)
        records = _matrix_to_records(features, target, None, self.target_field, None)
        if self.feature_prefix != "feature_":
            for row in records:
                for key in list(row):
                    if key.startswith("feature_"):
                        row[self.feature_prefix + key.removeprefix("feature_")] = row.pop(key)
        return DistributionBatch(
            records=records,
            metadata={
                "source_kind": "synthetic_constructor",
                "library": "scikit-learn",
                "generator": self.generator,
                "target_field": self.target_field,
            },
        )
