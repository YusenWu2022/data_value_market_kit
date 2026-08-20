from types import SimpleNamespace

from dvmk.core.config import load_yaml
from dvmk.core.io import read_jsonl
from dvmk.evaluation.common import litellm_judge


def test_documented_litellm_config_contract_without_external_api(monkeypatch):
    config = load_yaml("configs/evaluation/video_litellm_caption_fit.yaml")["evaluation"]
    metric_config = config["metrics"][0]
    calls = []

    def completion(**kwargs):
        calls.append(kwargs)
        return {"choices": [{"message": {"content": '{"score": 0.8, "reason": "useful"}'}}]}

    monkeypatch.setattr(
        litellm_judge,
        "ensure_import",
        lambda *args, **kwargs: SimpleNamespace(completion=completion),
    )
    metric = litellm_judge.LiteLLMSemanticJudgeMetric(**metric_config["params"])
    result = metric.compute(read_jsonl(config["data_sources"]["video"]))

    assert result.value == 0.8
    assert result.details["num_judged"] == 5
    assert len(calls) == 5
    assert all(call["model"] == "openai/gpt-4o-mini" for call in calls)
