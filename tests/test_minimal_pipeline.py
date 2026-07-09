from pathlib import Path
import json
from dvmk.evaluation.runner import run_evaluation
from dvmk.valuation.runner import run_valuation
from dvmk.pricing.runner import run_pricing


def test_minimal_pipeline(tmp_path):
    eval_out = tmp_path / "evaluation"
    val_out = tmp_path / "valuation"
    price_out = tmp_path / "pricing"
    eval_payload = run_evaluation("configs/evaluation/multimodal_minimal.yaml", str(eval_out))
    assert "text_diversity" in eval_payload["metrics"]
    value_payload = run_valuation("configs/valuation/minimal_user_task_value.yaml", str(eval_out / "evaluation_vector.json"), str(val_out))
    assert len(value_payload["values"]) == 2
    pricing_payload = run_pricing("configs/pricing/second_price_market.yaml", str(val_out / "value_results.json"), str(price_out))
    assert pricing_payload["mechanism"] == "pricing.second_price_market"
    assert Path(price_out / "payments.json").exists()
