import json
from pathlib import Path

import pytest

from dvmk.distribution.providers.parametric import ParametricDistribution
from dvmk.distribution.runner import _redact_config, run_distribution
from dvmk.distribution.transforms import split_records
from dvmk.evaluation.runner import run_evaluation


def _read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines()]


def test_parametric_constructor_is_seeded_and_supports_relationships():
    import random

    constructor = ParametricDistribution(
        num_rows=25,
        fields={
            "x": {"distribution": "normal", "mean": 2, "std": 0.5},
            "kind": {"distribution": "categorical", "values": ["a", "b"]},
        },
        relationships=[{"target": "label", "type": "threshold", "weights": {"x": 1}}],
    )
    first = constructor.generate(rng=random.Random(7)).records
    second = constructor.generate(rng=random.Random(7)).records
    assert first == second
    assert len(first) == 25
    assert {row["label"] for row in first} <= {0, 1}


def test_distribution_manifest_materializes_and_drives_evaluation(tmp_path):
    distribution_out = tmp_path / "distribution"
    evaluation_out = tmp_path / "evaluation"
    manifest = run_distribution(
        "configs/distribution/minimal_multimodal.yaml", str(distribution_out)
    )
    assert manifest["schema_version"] == "dvmk.distribution/v1"
    assert len(manifest["config_sha256"]) == 64
    assert set(manifest["sources"]) == {"text", "image", "audio", "video", "multimodal"}
    assert all((distribution_out / item["path"]).is_file() for item in manifest["sources"].values())

    evaluation = run_evaluation(
        "configs/evaluation/multimodal_minimal.yaml",
        str(evaluation_out),
        str(distribution_out / "distribution_manifest.json"),
    )
    assert evaluation["distribution_id"] == "demo_multimodal_distribution"
    assert "text_diversity" in evaluation["metrics"]


def test_manifest_configuration_redacts_credentials_and_url_queries():
    redacted = _redact_config(
        {
            "api_token": "do-not-store",
            "url": "https://user:password@example.test/data.jsonl?signature=secret",
            "nested": {"password": "do-not-store"},
        }
    )
    assert redacted["api_token"] == "<redacted>"
    assert redacted["nested"]["password"] == "<redacted>"
    assert redacted["url"] == "https://example.test/data.jsonl"


def test_manifest_integrity_is_checked(tmp_path):
    distribution_out = tmp_path / "distribution"
    manifest = run_distribution(
        "configs/distribution/minimal_multimodal.yaml", str(distribution_out)
    )
    text_path = distribution_out / manifest["sources"]["text"]["path"]
    text_path.write_text(text_path.read_text(encoding="utf-8") + '{"text": "tampered"}\n')
    with pytest.raises(ValueError, match="record count mismatch"):
        run_evaluation(
            "configs/evaluation/multimodal_minimal.yaml",
            str(tmp_path / "evaluation"),
            str(distribution_out / "distribution_manifest.json"),
        )


def test_group_and_temporal_splits_preserve_real_world_boundaries():
    import random

    records = [{"id": index, "hospital": f"h{index // 2}", "time": index} for index in range(12)]
    grouped, _ = split_records(
        records,
        {"method": "group", "field": "hospital", "ratios": {"train": 0.5, "test": 0.5}},
        random.Random(3),
    )
    train_groups = {row["hospital"] for row in grouped["train"]}
    test_groups = {row["hospital"] for row in grouped["test"]}
    assert train_groups.isdisjoint(test_groups)

    temporal, _ = split_records(
        list(reversed(records)),
        {"method": "temporal", "field": "time", "ratios": {"past": 0.5, "future": 0.5}},
        random.Random(3),
    )
    assert max(row["time"] for row in temporal["past"]) < min(
        row["time"] for row in temporal["future"]
    )


def test_shifted_distribution_config_has_all_records(tmp_path):
    manifest = run_distribution(
        "configs/distribution/synthetic_shifted_tabular.yaml", str(tmp_path)
    )
    assert set(manifest["sources"]) == {
        "credit.train",
        "credit.validation",
        "credit.test",
    }
    assert sum(item["record_count"] for item in manifest["sources"].values()) == 200
    records = []
    for item in manifest["sources"].values():
        records.extend(_read_jsonl(tmp_path / item["path"]))
    assert all(
        {"record_id", "region", "age", "income", "utilization", "defaulted"} <= row.keys()
        for row in records
    )


def test_sklearn_real_dataset_adapter_when_extra_is_installed():
    pytest.importorskip("sklearn")
    import random

    from dvmk.distribution.providers.sklearn_dataset import SklearnDatasetDistribution

    batch = SklearnDatasetDistribution(dataset="iris", max_records=5).generate(rng=random.Random(1))
    assert len(batch.records) == 5
    assert batch.metadata["catalog"] == "sklearn"
    assert "target" in batch.records[0]


def test_huggingface_local_adapter_when_extra_is_installed(tmp_path):
    pytest.importorskip("datasets")
    import random

    from dvmk.distribution.providers.huggingface_dataset import (
        HuggingFaceDatasetDistribution,
    )

    source = tmp_path / "rows.jsonl"
    source.write_text('{"text": "a"}\n{"text": "b"}\n', encoding="utf-8")
    batch = HuggingFaceDatasetDistribution(
        dataset="json",
        split="train",
        data_files=str(source),
        max_records=1,
    ).generate(rng=random.Random(1))
    assert batch.records == [{"text": "a"}]
    assert batch.metadata["catalog"] == "huggingface"


@pytest.mark.filterwarnings(
    "ignore:This process .* is multi-threaded, use of fork.*:DeprecationWarning"
)
def test_documented_optional_dataops_examples_when_extras_are_installed(tmp_path):
    pytest.importorskip("cleanlab")
    pytest.importorskip("sklearn")
    cleanlab_result = run_evaluation(
        "configs/evaluation/text_cleanlab_quality.yaml", str(tmp_path / "cleanlab")
    )
    mmd_result = run_evaluation(
        "configs/evaluation/preview_mmd_quality.yaml", str(tmp_path / "mmd")
    )
    assert 0.0 <= cleanlab_result["metrics"]["label_quality_cleanlab"] <= 1.0
    assert 0.0 <= mmd_result["metrics"]["distribution_fit_mmd"] <= 1.0
