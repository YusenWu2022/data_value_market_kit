import json

import pytest

from dvmk.pricing.base import Bid
from dvmk.pricing.mechanisms.contextual_bandit_posted_price import (
    ContextualBanditPostedPrice,
)
from dvmk.pricing.mechanisms.core_selecting_auction import CoreSelectingAuction
from dvmk.pricing.mechanisms.proportional_share_procurement import (
    ProportionalShareProcurement,
)
from dvmk.valuation.requirements import load_requirements
from dvmk.valuation.runner import run_valuation
from dvmk.valuation.symbolic import SymbolicPreferenceLearner


def test_requirements_loader_supports_json_yaml_jsonl_csv_and_tsv(tmp_path):
    fixtures = {
        "users.json": json.dumps({"users": [{"user_id": "json_user"}]}),
        "tasks.yaml": "tasks:\n  - task_id: yaml_task\n",
        "preferences.jsonl": (
            '{"record_type":"preference","metrics":{"quality":0.8},"rating":4}\n'
        ),
        "users.csv": "record_type,user_id,value_multiplier\nuser,001,1.2\n",
        "tasks.tsv": "record_type\ttask_id\ttask_multiplier\ntask\ttsv_task\t0.8\n",
    }
    loaded = {}
    for name, content in fixtures.items():
        path = tmp_path / name
        path.write_text(content, encoding="utf-8")
        loaded[name] = load_requirements(path)

    assert loaded["users.json"]["users"][0]["user_id"] == "json_user"
    assert loaded["tasks.yaml"]["tasks"][0]["task_id"] == "yaml_task"
    assert loaded["preferences.jsonl"]["preferences"][0]["rating"] == 4
    assert loaded["users.csv"]["users"][0]["value_multiplier"] == pytest.approx(1.2)
    assert loaded["users.csv"]["users"][0]["user_id"] == "001"
    assert loaded["tasks.tsv"]["tasks"][0]["task_multiplier"] == pytest.approx(0.8)


def test_symbolic_preference_learning_generates_audited_expression():
    preferences = [
        {"preferred": {"quality": 0.9, "risk": 0.1}, "rejected": {"quality": 0.3, "risk": 0.7}},
        {"preferred": {"quality": 0.8, "risk": 0.2}, "rejected": {"quality": 0.4, "risk": 0.6}},
        {"metrics": {"quality": 0.9, "risk": 0.1}, "rating": 9},
        {"metrics": {"quality": 0.3, "risk": 0.8}, "rating": 2},
    ]
    model = SymbolicPreferenceLearner(
        steps=300,
        reflection_rounds=2,
        monotonicity={"quality": "increasing", "risk": "decreasing"},
    ).fit(preferences)

    assert model.predict({"quality": 0.9, "risk": 0.1}) > model.predict(
        {"quality": 0.3, "risk": 0.7}
    )
    assert "quality" in model.expression()
    assert model.report["best_audit"]["pairwise_accuracy"] == 1.0
    assert len(model.report["reflection_history"]) == 2


def test_valuation_runner_imports_requirements_and_emits_formal_model(tmp_path):
    evaluation = tmp_path / "evaluation.json"
    evaluation.write_text(
        json.dumps({"product_id": "p", "metrics": {"quality": 0.85, "risk": 0.15}}),
        encoding="utf-8",
    )
    requirements = tmp_path / "requirements.json"
    requirements.write_text(
        json.dumps(
            {
                "users": [{"user_id": "buyer"}],
                "tasks": [{"task_id": "train"}],
                "preferences": [
                    {"preferred": {"quality": 0.9}, "rejected": {"quality": 0.2}},
                    {"metrics": {"quality": 0.9}, "rating": 9},
                    {"metrics": {"quality": 0.2}, "rating": 2},
                ],
            }
        ),
        encoding="utf-8",
    )
    config = tmp_path / "valuation.yaml"
    config.write_text(
        """valuation:
  requirements: [requirements.json]
  value_function:
    name: valuation.reflective_symbolic
    params: {base_price: 1000, steps: 200, reflection_rounds: 2}
""",
        encoding="utf-8",
    )
    payload = run_valuation(str(config), str(evaluation), str(tmp_path / "out"))

    assert len(payload["values"]) == 1
    assert payload["requirements"]["num_preferences"] == 3
    assert "formal_expression" in payload["values"][0]["explanation"]
    assert payload["formal_value_model"]["global"]["num_pairwise"] == 1


def test_core_selecting_payments_eliminate_vcg_blocking_deficit():
    mechanism = CoreSelectingAuction()
    result = mechanism.run(
        {},
        [],
        {"a": 1, "b": 1},
        {},
        {
            "package_bids": [
                {"bid_id": "ab", "buyer_id": "bundle", "items": ["a", "b"], "bid_value": 100},
                {"bid_id": "a", "buyer_id": "a_buyer", "items": ["a"], "bid_value": 70},
                {"bid_id": "b", "buyer_id": "b_buyer", "items": ["b"], "bid_value": 70},
            ]
        },
    )
    assert result.allocation == {"a_buyer": ["a"], "b_buyer": ["b"]}
    assert sum(result.diagnostics["vcg_payments"].values()) == pytest.approx(60)
    assert sum(result.payments.values()) == pytest.approx(100)
    assert result.diagnostics["in_core"] is True


def test_proportional_share_procurement_is_budget_feasible_and_ir():
    mechanism = ProportionalShareProcurement(budget=100)
    result = mechanism.run(
        {},
        [],
        {},
        {},
        {
            "asks": {
                "data": [
                    {"seller_id": "s1", "ask_price": 10, "contribution": 30},
                    {"seller_id": "s2", "ask_price": 20, "contribution": 40},
                    {"seller_id": "s3", "ask_price": 40, "contribution": 20},
                ]
            }
        },
    )
    assert result.payments["platform"] <= 100
    assert result.diagnostics["budget_feasible"] is True
    assert result.diagnostics["individually_rational"] is True


def test_contextual_bandit_exports_reusable_state():
    mechanism = ContextualBanditPostedPrice(
        price_grid=[10, 20], context_features=["fit"], min_trials_per_arm=1
    )
    bids = [
        Bid("b1", "p", 15, constraints={"context": {"fit": 1.0}}),
        Bid("b2", "p", 25, constraints={"context": {"fit": 0.5}}),
    ]
    result = mechanism.run({}, bids, {"p": 2}, {}, {})
    state = result.diagnostics["bandit_state"]
    assert state["p::10"]["trials"] == 1
    assert state["p::20"]["trials"] == 1

    next_result = mechanism.run(
        {},
        [Bid("b3", "p", 25, constraints={"context": {"fit": 0.9}})],
        {"p": 1},
        {},
        {"bandit_state": state},
    )
    assert next_result.diagnostics["rounds"][0]["mode"] == "linucb"
