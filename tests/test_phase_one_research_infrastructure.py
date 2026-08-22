import json
from pathlib import Path

import pytest

from dvmk.evaluation.base import BaseMetric, MetricResult
from dvmk.evaluation.registry import register_metric
from dvmk.evaluation.runner import run_evaluation
from dvmk.evaluation.task_utility.base import BaseTaskUtility, TaskUtilityResult
from dvmk.evaluation.task_utility.cache import CachedTaskUtility, FileTaskUtilityCache
from dvmk.evaluation.task_utility.registry import register_task_utility
from dvmk.pricing.runner import run_pricing
from dvmk.valuation.runner import run_valuation


@register_metric("test.group_scores")
class GroupScoreMetric(BaseMetric):
    name = "test.group_scores"
    modality = "tabular"
    dimension = "task_contribution"

    def compute(self, data, metadata=None, context=None):
        grouped = {}
        for row in data:
            grouped.setdefault(row["supplier_id"], []).append(float(row["quality"]))
        rows = [
            {"group_id": group_id, "score": sum(scores) / len(scores), "count": len(scores)}
            for group_id, scores in sorted(grouped.items())
        ]
        path = context["artifact_writer"].write_scores(rows, level="group")
        return MetricResult(
            name=self.name,
            value=sum(row["score"] for row in rows) / len(rows),
            level="group",
            modality=self.modality,
            dimension=self.dimension,
            details={"num_groups": len(rows)},
            artifacts={"group_scores": path},
            statistics={"num_observations": len(data)},
            granularity_key="supplier_id",
        )


class CountingUtility(BaseTaskUtility):
    name = "test.counting"

    def __init__(self):
        self.calls = 0

    def evaluate(self, train_data, evaluation_data=None, context=None):
        self.calls += 1
        return TaskUtilityResult(
            value=float(len(train_data)),
            metrics={"record_count": float(len(train_data))},
        )


@register_task_utility("test.runner_counting")
class RunnerCountingUtility(BaseTaskUtility):
    name = "test.runner_counting"
    calls = 0

    def evaluate(self, train_data, evaluation_data=None, context=None):
        type(self).calls += 1
        return TaskUtilityResult(value=float(len(train_data)))


@register_metric("test.cached_task_utility")
class CachedTaskUtilityMetric(BaseMetric):
    name = "test.cached_task_utility"
    modality = "tabular"
    dimension = "task_contribution"

    def compute(self, data, metadata=None, context=None):
        first = context["task_utility"].evaluate(data, context={"fold": "fixed"})
        second = context["task_utility"].evaluate(data, context={"fold": "fixed"})
        assert first.value == second.value
        return MetricResult(
            name=self.name,
            value=second.value,
            level="dataset",
            modality=self.modality,
            dimension=self.dimension,
            details={"second_cache_hit": second.details["cache_hit"]},
            artifacts={},
        )


def _write_evaluation_config(tmp_path: Path, metric_block: str) -> Path:
    data_path = tmp_path / "rows.jsonl"
    data_path.write_text(
        '{"record_id":"r1","supplier_id":"s1","quality":0.8}\n'
        '{"record_id":"r2","supplier_id":"s1","quality":0.6}\n'
        '{"record_id":"r3","supplier_id":"s2","quality":0.9}\n',
        encoding="utf-8",
    )
    config_path = tmp_path / "evaluation.yaml"
    config_path.write_text(
        "evaluation:\n"
        "  name: phase_one_test\n"
        "  product_id: p\n"
        "  seed: 17\n"
        f"  data_sources:\n    tabular: {data_path}\n"
        f"  metrics:\n{metric_block}",
        encoding="utf-8",
    )
    return config_path


def test_evaluation_writes_portable_group_scores_and_run_metadata(tmp_path):
    config_path = _write_evaluation_config(
        tmp_path,
        "    - name: test.group_scores\n      source: tabular\n",
    )
    output = tmp_path / "evaluation"
    payload = run_evaluation(str(config_path), str(output))

    assert payload["schema_version"] == "dvmk.evaluation/v2"
    assert payload["run_metadata"]["seed"] == 17
    assert len(payload["run_metadata"]["config_sha256"]) == 64
    assert payload["run_metadata"]["runtime_seconds"] >= 0
    result = payload["metric_results"][0]
    assert result["statistics"] == {"num_observations": 3}
    assert result["granularity_key"] == "supplier_id"
    score_path = output / result["artifacts"]["group_scores"]
    scores = [json.loads(line) for line in score_path.read_text().splitlines()]
    assert [row["group_id"] for row in scores] == ["s1", "s2"]
    assert all(row["level"] == "group" for row in scores)


def test_task_utility_cache_is_content_addressed_and_reused(tmp_path):
    utility = CountingUtility()
    cache = FileTaskUtilityCache(tmp_path / "cache")
    cached = CachedTaskUtility(
        utility,
        {"name": utility.name, "params": {}},
        cache,
    )
    rows = [{"x": 1}, {"x": 2}]
    first = cached.evaluate(rows, context={"fold": 1})
    second = cached.evaluate(rows, context={"fold": 1})
    changed = cached.evaluate([{"x": 1}, {"x": 3}], context={"fold": 1})

    assert utility.calls == 2
    assert first.details["cache_hit"] is False
    assert second.details["cache_hit"] is True
    assert changed.details["cache_hit"] is False
    assert cache.diagnostics()["hits"] == 1
    assert cache.diagnostics()["misses"] == 2


def test_evaluation_runner_injects_cached_task_utility(tmp_path):
    RunnerCountingUtility.calls = 0
    config_path = _write_evaluation_config(
        tmp_path,
        "    - name: test.cached_task_utility\n"
        "      source: tabular\n"
        "      task_utility:\n"
        "        name: test.runner_counting\n",
    )
    payload = run_evaluation(str(config_path), str(tmp_path / "evaluation"))

    assert RunnerCountingUtility.calls == 1
    assert payload["metric_results"][0]["details"]["second_cache_hit"] is True
    assert payload["task_utility_cache"]["hits"] == 1
    assert payload["task_utility_cache"]["misses"] == 1


def test_optional_sklearn_task_utilities_use_fixed_evaluation_data():
    pytest.importorskip("sklearn")
    from dvmk.evaluation.task_utility.sklearn_tasks import (
        SklearnClassificationUtility,
        SklearnRegressionUtility,
    )

    classification = SklearnClassificationUtility(target_field="y", feature_fields=["x"])
    classification_result = classification.evaluate(
        [
            {"x": 0.0, "y": 0},
            {"x": 0.1, "y": 0},
            {"x": 0.9, "y": 1},
            {"x": 1.0, "y": 1},
        ],
        [{"x": 0.2, "y": 0}, {"x": 0.8, "y": 1}],
    )
    regression = SklearnRegressionUtility(target_field="y", feature_fields=["x"])
    regression_result = regression.evaluate(
        [{"x": value, "y": value} for value in (0.0, 1.0, 2.0, 3.0)],
        [{"x": 1.5, "y": 1.5}, {"x": 2.5, "y": 2.5}],
    )

    assert classification_result.value == pytest.approx(1.0)
    assert regression_result.value > 0.9


def _write_multitask_values(path: Path) -> None:
    path.write_text(
        json.dumps(
            {
                "schema_version": "dvmk.valuation/v2",
                "product_id": "p",
                "values": [
                    {
                        "product_id": "p",
                        "user_id": "buyer",
                        "task_id": "task_low",
                        "value": 10,
                        "currency": "USD",
                    },
                    {
                        "product_id": "p",
                        "user_id": "buyer",
                        "task_id": "task_high",
                        "value": 20,
                        "currency": "USD",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )


def _write_pricing_config(path: Path, task_aggregation: str | None) -> None:
    aggregation = f"  task_aggregation: {task_aggregation}\n" if task_aggregation else ""
    path.write_text(
        "pricing:\n"
        "  seed: 23\n"
        f"{aggregation}"
        "  mechanism:\n"
        "    name: pricing.second_price_market\n"
        "    params: {reserve_price: 0}\n"
        "  bids: {mode: truthful}\n"
        "  supply: {p: 1}\n"
        "  demand: {buyer: 1}\n",
        encoding="utf-8",
    )


def test_pricing_rejects_implicit_multitask_overwrite(tmp_path):
    values = tmp_path / "values.json"
    config = tmp_path / "pricing.yaml"
    _write_multitask_values(values)
    _write_pricing_config(config, None)

    with pytest.raises(ValueError, match="never silently overwritten"):
        run_pricing(str(config), str(values), str(tmp_path / "pricing"))


def test_pricing_preserves_task_values_and_selected_task(tmp_path):
    values = tmp_path / "values.json"
    config = tmp_path / "pricing.yaml"
    _write_multitask_values(values)
    _write_pricing_config(config, "max")

    payload = run_pricing(str(config), str(values), str(tmp_path / "pricing"))

    assert payload["schema_version"] == "dvmk.pricing/v2"
    assert payload["task_values"]["buyer"]["task_low"]["p"] == 10
    assert payload["task_values"]["buyer"]["task_high"]["p"] == 20
    assert payload["bids"][0]["task_id"] == "task_high"
    assert payload["bids"][0]["metadata"]["task_ids"] == ["task_low", "task_high"]
    assert payload["run_metadata"]["seed"] == 23


def test_three_stage_artifacts_have_versions_and_provenance(tmp_path):
    evaluation_config = _write_evaluation_config(
        tmp_path,
        "    - name: test.group_scores\n      source: tabular\n",
    )
    eval_out = tmp_path / "evaluation"
    run_evaluation(str(evaluation_config), str(eval_out))
    valuation = run_valuation(
        "configs/valuation/minimal_user_task_value.yaml",
        str(eval_out / "evaluation_vector.json"),
        str(tmp_path / "valuation"),
    )

    assert valuation["schema_version"] == "dvmk.valuation/v2"
    assert valuation["run_metadata"]["input_artifacts"][0]["role"] == "evaluation_vector"
