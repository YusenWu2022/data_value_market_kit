import hashlib
import json
import random
from collections import Counter
from pathlib import Path

import pytest

from dvmk.distribution.runner import run_distribution
from dvmk.distribution.transforms import apply_transforms, split_records


def _read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines()]


def test_group_assignment_is_seeded_and_dirichlet_supports_label_skew():
    records = [{"record_id": index, "label": index % 3} for index in range(120)]
    transforms = [
        {
            "type": "assign_groups",
            "field": "supplier_id",
            "values": ["a", "b", "c"],
            "method": "dirichlet",
            "label_field": "label",
            "concentration": 0.05,
        }
    ]
    first, audit = apply_transforms(records, transforms, random.Random(7))
    second, _ = apply_transforms(records, transforms, random.Random(7))

    assert first == second
    assert audit == [{"type": "assign_groups", "input_count": 120, "output_count": 120}]
    assert {row["supplier_id"] for row in first} <= {"a", "b", "c"}
    # A low-concentration Dirichlet draw should produce non-IID label ownership.
    dominant = []
    for label in range(3):
        counts = Counter(row["supplier_id"] for row in first if row["label"] == label)
        dominant.append(counts.most_common(1)[0][0])
    assert len(set(dominant)) >= 2

    with pytest.raises(ValueError, match="concentration must be positive"):
        apply_transforms(
            records,
            [{**transforms[0], "concentration": 0}],
            random.Random(7),
        )


def test_overlap_and_long_tail_have_deterministic_lineage():
    records = [
        {"record_id": index, "supplier_id": "a" if index < 10 else "b", "label": index % 3}
        for index in range(20)
    ]
    overlapped, audit, oracle = apply_transforms(
        records,
        [{"type": "cross_group_overlap", "overlap_rate": 0.25}],
        random.Random(3),
        return_oracle=True,
    )
    assert len(overlapped) == 25
    assert audit[0]["output_count"] == 25
    copied = [row for row in overlapped if "_dvmk_parent_oracle_id" in row]
    assert len(copied) == 5
    assert all(row["_dvmk_parent_oracle_id"] != row["_dvmk_oracle_id"] for row in copied)
    assert len({row["_dvmk_oracle_id"] for row in overlapped}) == len(overlapped)
    assert len(oracle["row_trace"]) == len(overlapped)

    long_tail, _ = apply_transforms(
        records,
        [{"type": "long_tail", "field": "label", "values": [0, 1, 2], "exponent": 3, "size": 300}],
        random.Random(9),
    )
    counts = Counter(row["label"] for row in long_tail)
    assert len(long_tail) == 300
    assert counts[0] > counts[1] > counts[2]

    unchanged, _ = apply_transforms(
        records,
        [{"type": "cross_group_overlap", "overlap_rate": 0}],
        random.Random(3),
    )
    assert unchanged == records

    near, _, _ = apply_transforms(
        records,
        [
            {
                "type": "near_duplicate",
                "rate": 0.2,
                "id_field": "record_id",
                "numeric_fields": ["label"],
                "std": 0.1,
            }
        ],
        random.Random(3),
        return_oracle=True,
    )
    assert len(near) == 24
    assert sum(row.get("_dvmk_parent_oracle_id") is not None for row in near) == 4


def test_mcar_mar_and_mnar_missingness_are_explicit_and_validated():
    records = [
        {"id": index, "segment": "high" if index < 20 else "low", "risk": index < 20, "x": 1}
        for index in range(40)
    ]
    mar, audit = apply_transforms(
        records,
        [
            {
                "type": "missingness",
                "mechanism": "mar",
                "fields": ["x"],
                "probability": 0.5,
                "condition_field": "segment",
                "condition_values": ["high"],
                "active_multiplier": 2,
            }
        ],
        random.Random(2),
    )
    assert audit[0]["mechanism"] == "mar"
    assert all(row["x"] is None for row in mar[:20])
    assert any(row["x"] is not None for row in mar[20:])

    mnar, _ = apply_transforms(
        records,
        [
            {
                "type": "missingness",
                "mechanism": "mnar",
                "fields": ["x"],
                "probability": 0.5,
                "target_field": "risk",
                "missing_values": [True],
            }
        ],
        random.Random(2),
    )
    assert all(row["x"] is None for row in mnar[:20])
    assert any(row["x"] is not None for row in mnar[20:])

    with pytest.raises(ValueError, match="requires 'condition_field'"):
        apply_transforms(
            records,
            [{"type": "missingness", "mechanism": "mar", "fields": ["x"]}],
            random.Random(2),
        )
    with pytest.raises(ValueError, match=r"must be in \[0, 1\]"):
        apply_transforms(
            records,
            [{"type": "missingness", "probability": 1.1, "fields": ["x"]}],
            random.Random(2),
        )


@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        ("abrupt", ["a", "a", "b", "b", "c", "c"]),
        ("gradual", ["a", "a", "a", "b", "b", "c"]),
        ("recurring", ["a", "a", "b", "b", "c", "c"]),
    ],
)
def test_drift_regimes_preserve_input_order(mode, expected):
    records = [{"id": index, "time": value} for index, value in enumerate([5, 0, 4, 1, 3, 2])]
    shifted, _ = apply_transforms(
        records,
        [{"type": "drift", "mode": mode, "field": "time", "regimes": ["a", "b", "c"], "period": 2}],
        random.Random(1),
    )
    assert [row["id"] for row in shifted] == list(range(6))
    ordered_regimes = [row["regime"] for row in sorted(shifted, key=lambda row: row["time"])]
    assert ordered_regimes == expected


def test_complementary_views_keep_ids_and_private_lineage_until_materialization():
    records = [
        {
            "record_id": "r1",
            "image": "a.png",
            "text": "caption",
            "label": 1,
            "_dvmk_oracle_id": "r1",
        }
    ]
    views, metadata = split_records(
        records,
        {
            "method": "complementary_views",
            "views": {
                "vision": {"fields": ["image", "label"]},
                "language": {"fields": ["text", "label"]},
            },
        },
        random.Random(1),
    )
    assert set(views) == {"vision", "language"}
    assert views["vision"][0] == {
        "record_id": "r1",
        "image": "a.png",
        "label": 1,
        "view_id": "vision",
        "_dvmk_oracle_id": "r1",
    }
    assert "text" not in views["vision"][0]
    assert "image" not in views["language"][0]
    assert metadata["counts"] == {"vision": 1, "language": 1}


def test_runner_writes_separate_oracle_artifacts_without_public_field_leakage(tmp_path):
    config = tmp_path / "distribution.yaml"
    config.write_text(
        """
distribution:
  id: phase_two_test
  seed: 17
  oracle:
    enabled: true
  sources:
    - id: offers
      provider: synthetic.parametric
      params:
        num_rows: 20
        fields:
          record_id: {distribution: sequence, start: 1}
          label: {distribution: categorical, values: [a, b]}
          image: {distribution: categorical, values: [a.png, b.png]}
          text: {distribution: categorical, values: [alpha, beta]}
      transforms:
        - type: assign_groups
          values: [supplier_a, supplier_b]
        - type: cross_group_overlap
          overlap_rate: 0.2
      split:
        method: views
        views:
          image_view: {fields: [image, label, supplier_id]}
          text_view: {fields: [text, label, supplier_id]}
""".strip()
        + "\n",
        encoding="utf-8",
    )
    manifest = run_distribution(str(config), str(tmp_path / "out"))

    assert set(manifest["sources"]) == {"offers.image_view", "offers.text_view"}
    for source in manifest["sources"].values():
        public_rows = _read_jsonl(tmp_path / "out" / source["path"])
        oracle_path = tmp_path / "out" / source["oracle_artifact"]
        oracle = json.loads(oracle_path.read_text(encoding="utf-8"))
        assert oracle["schema_version"] == "dvmk.distribution_oracle/v1"
        assert source["oracle_schema_version"] == "dvmk.distribution_oracle/v1"
        assert source["record_count"] == source["oracle_record_count"]
        assert len(public_rows) == len(oracle["row_trace"])
        assert source["oracle_sha256"] == hashlib.sha256(oracle_path.read_bytes()).hexdigest()
        assert all(not any(key.startswith("_dvmk_") for key in row) for row in public_rows)
        assert all(item["oracle_id"] is not None for item in oracle["row_trace"])
        assert any(item["parent_oracle_id"] is not None for item in oracle["row_trace"])


def test_runner_does_not_write_oracle_when_disabled(tmp_path):
    config = tmp_path / "distribution.yaml"
    config.write_text(
        """
distribution:
  id: no_oracle
  sources:
    - id: rows
      provider: synthetic.parametric
      params:
        num_rows: 2
        fields:
          id: {distribution: sequence}
""".strip()
        + "\n",
        encoding="utf-8",
    )
    manifest = run_distribution(str(config), str(tmp_path / "out"))
    source = manifest["sources"]["rows"]
    assert "oracle_artifact" not in source
    assert not (tmp_path / "out" / "oracle").exists()
