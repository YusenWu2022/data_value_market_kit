![Data worth pipe](logo.PNG)

# Data Value Market Kit

**Data Value Market Kit (DVMK)** is an extensible open-source reference implementation for a three-stage data quality, data valuation, and data pricing pipeline:

```text
Raw data product
  -> Evaluation: modality-specific metrics -> evaluation vector
  -> Valuation: user/task-specific utility model -> value scalar
  -> Pricing: market mechanism + bids + supply-demand -> allocation and payment
```

The repository is designed for data marketplaces, data procurement teams, data-centric AI researchers, and platform engineers who need a clean separation between:

1. **Evaluation**: measure the intrinsic quality and usability of a data product without committing to one buyer or one market rule.
2. **Valuation**: convert the evaluation vector into a value scalar for a specific user, task, right bundle, and adoption cost model.
3. **Pricing**: run a market mechanism that combines values, bids, supply constraints, demand, reserve prices, and strategic interaction to determine allocation and payment.

The architecture is inspired by three families of open-source systems. Data quality frameworks such as Great Expectations/GX Core show the value of explicit, documented, reusable data checks. Data valuation frameworks such as OpenDataVal show that valuation algorithms should be modular and benchmarkable. Game and market simulation frameworks such as OpenSpiel show that pricing mechanisms should be treated as explicit game environments rather than hidden post-processing rules.

## Why this repository exists

Most data quality systems stop at validation reports. Most data valuation systems focus on model contribution scores. Most pricing prototypes mix valuation, bidding, and payment rules in one script. DVMK separates these concerns so that teams can answer three different questions with three different interfaces:

- **Evaluation** asks: *What measurable quality, risk, diversity, alignment, and adaptivity properties does this data product have?*
- **Valuation** asks: *How much is this evaluated product worth to this buyer in this task context under this license and adoption cost?*
- **Pricing** asks: *Given values, bids, market supply, demand, and a selected mechanism, who gets the data and how much do they pay?*

The separation makes the repo easy to extend. Adding a new text metric should not require editing auction code. Adding a VCG payment rule should not require changing video quality functions. Adding a new buyer-specific valuation model should not require re-running raw data parsing if an evaluation vector already exists.

## Repository status

This package is a **minimal working reference implementation**. It includes:

- A Python package under `src/dvmk`.
- A command-line interface: `dvmk evaluate`, `dvmk value`, `dvmk price`, and `dvmk run`.
- Built-in metrics for text, image, audio, video, and multimodal products.
- A plugin-style registry for metrics, valuators, and pricing mechanisms.
- YAML configuration files for all stages.
- Small JSONL example datasets.
- An end-to-end demo that produces an evaluation vector, user-specific values, and market payments.

The included metrics are intentionally lightweight so the demo can run without GPU-heavy dependencies. The directory structure is prepared for production metrics such as CLIP/X-CLIP alignment, ffprobe-based video checks, speech quality models, LLM judges, Shapley estimators, influence functions, and game-theoretic mechanism adapters.

## Installation

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
```

The minimal demo only requires the dependencies listed in `pyproject.toml`. Optional production integrations can be added later, for example `opencv-python`, `torch`, `transformers`, `librosa`, `soundfile`, `great_expectations`, `opendataval`, `nashpy`, or `open_spiel`.

## Quickstart

Run the complete demo:

```bash
dvmk run --config configs/pipeline/minimal_end_to_end.yaml
```

Or run each stage separately:

```bash
# 1. Evaluate a multimodal sample product.
dvmk evaluate \
  --config configs/evaluation/multimodal_minimal.yaml \
  --output outputs/demo/evaluation

# 2. Convert the evaluation vector into buyer/task-specific values.
dvmk value \
  --config configs/valuation/minimal_user_task_value.yaml \
  --eval-vector outputs/demo/evaluation/evaluation_vector.json \
  --output outputs/demo/valuation

# 3. Run a market mechanism and compute payments.
dvmk price \
  --config configs/pricing/second_price_market.yaml \
  --values outputs/demo/valuation/value_results.json \
  --output outputs/demo/pricing
```

Expected output:

```text
outputs/demo/
├── evaluation/evaluation_vector.json
├── valuation/value_results.json
├── pricing/payments.json
└── reports/report.md
```

## Only run single-media evaluation

pip install -e ".[video]"

PYTHONPATH=src python -m dvmk.cli evaluate \
  --config configs/evaluation/video_cv_quality.yaml \
  --output outputs/demo/video_evaluation

## Conceptual model

### Data product

A data product is the sellable unit in the market. It may be a raw dataset, a processed package, a streaming source, a set of API query rights, a preview sample, a labeled video pack, a text corpus, or a multimodal training product. In this minimal repo, a product is represented by a manifest file and metadata fields.

### Evaluation vector

An evaluation vector is a dictionary of normalized metric scores, typically in `[0, 1]`. It is not a price and it is not a buyer-specific value. It is a reusable quality representation.

Example:

```json
{
  "format_validity": 0.95,
  "safety_compliance": 0.90,
  "annotation_quality": 0.82,
  "semantic_consistency": 0.78,
  "diversity": 0.70,
  "model_adaptivity": 0.80
}
```

### Valuation result

A valuation function receives an evaluation vector plus user/task context. It returns a monetary or utility-like scalar. Two buyers may assign different values to the same product because their tasks, existing data, risk tolerance, right bundles, and adoption costs differ.

### Pricing result

A pricing mechanism receives values, bids, supply, demand, and mechanism parameters. It returns allocation and payment. The mechanism can be a posted price, first-price auction, second-price auction, VCG-style mechanism, menu pricing rule, Stackelberg procurement model, or supply-demand clearing rule.

## Built-in minimal metrics

The repository includes one lightweight code example for each modality directory:

| Modality | File | Metric | Purpose |
|---|---|---|---|
| Text | `src/dvmk/evaluation/text/lexical_diversity.py` | lexical diversity | Measures token variety in a text corpus. |
| Image | `src/dvmk/evaluation/image/metadata_quality.py` | image metadata quality | Checks whether image records have usable width/height/format metadata. |
| Audio | `src/dvmk/evaluation/audio/metadata_quality.py` | audio metadata quality | Checks duration, sampling rate, format, and channel metadata. |
| Video | `src/dvmk/evaluation/video/motion_metadata.py` | video motion metadata | Approximates usable video value from duration, fps, resolution, and motion score metadata. |
| Multimodal | `src/dvmk/evaluation/multimodal/package_integrity.py` | package integrity | Checks whether required modalities are present for each product item. |

The examples are intentionally simple and inspect JSONL metadata rather than raw media files. This makes the minimal repo runnable everywhere while preserving the same interface that heavier production metrics would use.

## Extension design

### Add a new metric

Create a Python file under a modality directory or under `plugins/evaluation/`:

```python
from dvmk.evaluation.base import BaseMetric, MetricResult
from dvmk.evaluation.registry import register_metric

@register_metric("text.my_metric")
class MyMetric(BaseMetric):
    name = "text.my_metric"
    modality = "text"
    dimension = "custom"

    def compute(self, data, metadata=None, context=None):
        return MetricResult(
            name=self.name,
            value=1.0,
            level="dataset",
            modality=self.modality,
            dimension=self.dimension,
            details={},
            artifacts={},
        )
```

Then reference it in YAML:

```yaml
metrics:
  - name: text.my_metric
    params: {}
```

### Add a new valuation function

Subclass `BaseValuator`, register it with `@register_valuator`, and reference it in a valuation YAML file.

### Add a new pricing mechanism

Subclass `BaseMarketMechanism`, register it with `@register_mechanism`, and reference it in a pricing YAML file.

## Configuration-first workflow

All stages are configured through YAML. This makes experiments reproducible and easy to compare:

- `configs/evaluation/*.yaml` defines which metric functions are used.
- `configs/valuation/*.yaml` defines buyer profiles, task weights, right multipliers, and value functions.
- `configs/pricing/*.yaml` defines bids, supply, reserve prices, and payment rules.
- `configs/pipeline/*.yaml` composes the full run.

## LLM usage policy in this repo

LLM-based judging is useful for tasks such as semantic alignment, safety context review, event completeness, and task-specific suitability. DVMK treats LLM judges as optional evaluators, not as a mandatory dependency. A production deployment should use a staged workflow:

1. Cheap rules and metadata checks for full-batch filtering.
2. Small models for alignment, safety, motion, classification, and duplicate detection.
3. LLM or multimodal-LLM judges only for high-risk, high-value, or ambiguous samples.

This design controls cost and keeps the evaluation vector auditable.

## Minimal end-to-end pipeline

The default pipeline uses:

- Five evaluation metrics: one each for text, image, audio, video, and multimodal package integrity.
- One valuation function: a weighted, rights-adjusted, cost-adjusted user/task value function.
- One pricing mechanism: a multi-product second-price market.

Run:

```bash
dvmk run --config configs/pipeline/minimal_end_to_end.yaml
```

The generated report explains how each stage was computed.

## Development

```bash
pip install -e .[dev]
pytest
ruff check src tests
```

## Roadmap

- Production video metrics: ffprobe, PySceneDetect, optical flow, tracking, CLIP/X-CLIP alignment, watermark and privacy detection.
- Production audio metrics: ffprobe/soundfile, SNR, DNSMOS, ASR alignment, diarization error rate.
- Production text metrics: PPL, MinHash/SimHash duplicate detection, factuality, NLI label consistency, PII detection.
- Valuation algorithms: Shapley, influence functions, distribution-distance valuation, fairshare-style contribution scores.
- Pricing mechanisms: VCG, menu pricing, Stackelberg procurement, derivative-aware no-arbitrage pricing, repeated-market simulation.
- Benchmark adapters: OpenDataVal-style valuation benchmark and DataPerf-style data-centric leaderboard reports.

## License

MIT License. See `LICENSE`.
