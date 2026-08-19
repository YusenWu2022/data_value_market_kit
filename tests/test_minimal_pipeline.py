from pathlib import Path

from dvmk.cli import main
from dvmk.evaluation.runner import run_evaluation
from dvmk.pricing.runner import run_pricing
from dvmk.valuation.runner import run_valuation


def test_minimal_pipeline(tmp_path):
    eval_out = tmp_path / "evaluation"
    val_out = tmp_path / "valuation"
    price_out = tmp_path / "pricing"
    eval_payload = run_evaluation("configs/evaluation/multimodal_minimal.yaml", str(eval_out))
    assert "text_diversity" in eval_payload["metrics"]
    value_payload = run_valuation(
        "configs/valuation/minimal_user_task_value.yaml",
        str(eval_out / "evaluation_vector.json"),
        str(val_out),
    )
    assert len(value_payload["values"]) == 2
    pricing_payload = run_pricing(
        "configs/pricing/second_price_market.yaml",
        str(val_out / "value_results.json"),
        str(price_out),
    )
    assert pricing_payload["mechanism"] == "pricing.second_price_market"
    assert Path(price_out / "payments.json").exists()


def test_four_stage_pipeline(tmp_path):
    config = tmp_path / "pipeline.yaml"
    config.write_text(
        "pipeline:\n"
        f"  output_dir: {tmp_path / 'four_stage'}\n"
        "  distribution_config: configs/distribution/minimal_multimodal.yaml\n"
        "  evaluation_config: configs/evaluation/multimodal_minimal.yaml\n"
        "  valuation_config: configs/valuation/minimal_user_task_value.yaml\n"
        "  pricing_config: configs/pricing/second_price_market.yaml\n",
        encoding="utf-8",
    )
    main(["run", "--config", str(config)])
    output = tmp_path / "four_stage"
    assert (output / "distribution" / "distribution_manifest.json").is_file()
    assert (output / "evaluation" / "evaluation_vector.json").is_file()
    assert (output / "valuation" / "value_results.json").is_file()
    assert (output / "pricing" / "payments.json").is_file()
    assert "## Distribution" in (output / "reports" / "report.md").read_text()
    valuation = (output / "valuation" / "value_results.json").read_text()
    pricing = (output / "pricing" / "payments.json").read_text()
    assert "demo_multimodal_distribution" in valuation
    assert "demo_multimodal_distribution" in pricing
