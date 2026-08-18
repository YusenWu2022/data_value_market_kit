from dvmk.core.plugins import load_plugin_file
from dvmk.evaluation.runner import run_evaluation


def test_local_plugin_metric(tmp_path):
    load_plugin_file("plugins/evaluation/custom_text_metric.py")
    payload = run_evaluation(
        "configs/evaluation/plugin_text_count.yaml",
        str(tmp_path / "plugin_eval"),
    )
    assert "text_record_count_score" in payload["metrics"]
