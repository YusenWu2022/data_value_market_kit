"""Optional sklearn task utilities for contribution-style evaluation metrics."""

from __future__ import annotations

from typing import Any

from .base import BaseTaskUtility, TaskUtilityResult
from .registry import register_task_utility


def _features(row: dict[str, Any], target_field: str, feature_fields: list[str] | None):
    fields = feature_fields or [key for key in row if key != target_field]
    return {key: row.get(key) for key in fields}


class _SklearnTaskUtility(BaseTaskUtility):
    def __init__(
        self,
        *,
        target_field: str = "label",
        feature_fields: list[str] | None = None,
        metric: str,
        seed: int = 0,
        test_size: float = 0.25,
    ):
        if not 0 < float(test_size) < 1:
            raise ValueError("test_size must be between 0 and 1")
        self.target_field = str(target_field)
        self.feature_fields = list(feature_fields) if feature_fields else None
        self.metric = str(metric)
        self.seed = int(seed)
        self.test_size = float(test_size)

    def _split(self, train_data, evaluation_data, *, classification: bool):
        if not train_data:
            return [], [], [], []
        rows = [row for row in train_data if self.target_field in row]
        if evaluation_data is not None:
            eval_rows = [row for row in evaluation_data if self.target_field in row]
            return rows, eval_rows, [row[self.target_field] for row in rows], [
                row[self.target_field] for row in eval_rows
            ]
        if len(rows) < 4:
            return rows, rows, [row[self.target_field] for row in rows], [
                row[self.target_field] for row in rows
            ]
        try:
            from sklearn.model_selection import train_test_split
        except ImportError as exc:
            raise ImportError(
                "scikit-learn task utilities require `python -m pip install -e '.[dataops]'`"
            ) from exc
        labels = [row[self.target_field] for row in rows]
        stratify = labels if classification and len(set(labels)) > 1 else None
        try:
            train_rows, eval_rows = train_test_split(
                rows,
                test_size=self.test_size,
                random_state=self.seed,
                stratify=stratify,
            )
        except ValueError:
            train_rows, eval_rows = train_test_split(
                rows, test_size=self.test_size, random_state=self.seed
            )
        return train_rows, eval_rows, [row[self.target_field] for row in train_rows], [
            row[self.target_field] for row in eval_rows
        ]


@register_task_utility("task.sklearn_classification")
class SklearnClassificationUtility(_SklearnTaskUtility):
    name = "task.sklearn_classification"

    def __init__(self, metric: str = "accuracy", **kwargs):
        if metric not in {"accuracy", "balanced_accuracy", "f1_macro"}:
            raise ValueError("classification metric must be accuracy, balanced_accuracy, or f1_macro")
        super().__init__(metric=metric, **kwargs)

    def evaluate(self, train_data, evaluation_data=None, context=None):
        try:
            from sklearn.feature_extraction import DictVectorizer
            from sklearn.linear_model import LogisticRegression
            from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score
        except ImportError as exc:
            raise ImportError(
                "scikit-learn task utilities require `python -m pip install -e '.[dataops]'`"
            ) from exc
        train_rows, eval_rows, y_train, y_eval = self._split(
            train_data, evaluation_data, classification=True
        )
        if not train_rows or not eval_rows:
            return TaskUtilityResult(0.0, warnings=["No usable train/evaluation rows."])
        if len(set(y_train)) < 2:
            prediction = [y_train[0]] * len(y_eval)
            warning = ["Training subset has one class; used a constant predictor."]
        else:
            vectorizer = DictVectorizer(sparse=True)
            x_train = vectorizer.fit_transform(
                [_features(row, self.target_field, self.feature_fields) for row in train_rows]
            )
            x_eval = vectorizer.transform(
                [_features(row, self.target_field, self.feature_fields) for row in eval_rows]
            )
            model = LogisticRegression(max_iter=1000, random_state=self.seed)
            model.fit(x_train, y_train)
            prediction = model.predict(x_eval)
            warning = []
        if self.metric == "accuracy":
            value = accuracy_score(y_eval, prediction)
        elif self.metric == "balanced_accuracy":
            value = balanced_accuracy_score(y_eval, prediction)
        else:
            value = f1_score(y_eval, prediction, average="macro", zero_division=0)
        return TaskUtilityResult(
            value=float(value),
            metrics={self.metric: float(value)},
            details={"num_train": len(train_rows), "num_evaluation": len(eval_rows)},
            warnings=warning,
        )


@register_task_utility("task.sklearn_regression")
class SklearnRegressionUtility(_SklearnTaskUtility):
    name = "task.sklearn_regression"

    def __init__(self, metric: str = "r2", **kwargs):
        if metric not in {"r2", "negative_mse"}:
            raise ValueError("regression metric must be r2 or negative_mse")
        super().__init__(metric=metric, **kwargs)

    def evaluate(self, train_data, evaluation_data=None, context=None):
        try:
            from sklearn.feature_extraction import DictVectorizer
            from sklearn.linear_model import Ridge
            from sklearn.metrics import mean_squared_error, r2_score
        except ImportError as exc:
            raise ImportError(
                "scikit-learn task utilities require `python -m pip install -e '.[dataops]'`"
            ) from exc
        train_rows, eval_rows, y_train, y_eval = self._split(
            train_data, evaluation_data, classification=False
        )
        if not train_rows or not eval_rows:
            return TaskUtilityResult(0.0, warnings=["No usable train/evaluation rows."])
        vectorizer = DictVectorizer(sparse=True)
        x_train = vectorizer.fit_transform(
            [_features(row, self.target_field, self.feature_fields) for row in train_rows]
        )
        x_eval = vectorizer.transform(
            [_features(row, self.target_field, self.feature_fields) for row in eval_rows]
        )
        model = Ridge()
        model.fit(x_train, [float(value) for value in y_train])
        prediction = model.predict(x_eval)
        if self.metric == "r2":
            value = float(r2_score([float(value) for value in y_eval], prediction))
        else:
            value = -float(mean_squared_error([float(value) for value in y_eval], prediction))
        return TaskUtilityResult(
            value=value,
            metrics={self.metric: value},
            details={"num_train": len(train_rows), "num_evaluation": len(eval_rows)},
        )
