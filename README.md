![Data worth pipeline](logo.PNG)

# Data Value Market Kit

Data Value Market Kit (DVMK) is a configuration-first reference implementation for constructing data distributions, evaluating data quality, valuing data for a buyer/task, and determining allocation and payment through a market mechanism.

```text
Dataset catalog / local data / distribution constructor
  -> Distribution: materialized named sources + provenance manifest
  -> Evaluation: modality-specific metrics -> evaluation vector
  -> Valuation: buyer/task-specific utility -> value scalar
  -> Pricing: mechanism + bids + supply/demand -> allocation and payment
```

The four layers use file contracts rather than hidden in-process objects. You can therefore run the complete pipeline or start from any intermediate artifact. The former three-stage `evaluation -> valuation -> pricing` workflow remains backward compatible.

Chinese documentation: [README_CN.md](README_CN.md)

## What is included

- A Python package under `src/dvmk` and the `dvmk` CLI.
- A data-distribution layer for real datasets, catalog adapters, statistical constructors, dataset shifts, and leakage-safe splits.
- Built-in evaluation metrics for text, image, audio, video, and multimodal products.
- Buyer/task-specific valuation functions.
- Posted-price, auction, VCG-style, menu, procurement, and contribution-aware pricing mechanisms.
- A reproducible market benchmark runner for mechanism, bid-policy, repeated-round, and long-horizon comparisons.
- Registries and repeatable `--plugin-file` loading for all extension types.
- YAML examples, small JSONL fixtures, tests, and runnable three- and four-stage demos.

The minimal demo uses only PyYAML. Heavy integrations remain optional.

## Installation

Run commands from the repository root:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
dvmk --help
```

Windows PowerShell activation is `.venv\Scripts\Activate.ps1`.

Optional extras:

```bash
python -m pip install -e ".[video]"    # OpenCV/scikit-image/video tooling
python -m pip install -e ".[dataops]"  # pandas/scikit-learn/cleanlab
python -m pip install -e ".[datasets]" # Hugging Face Datasets adapter
python -m pip install -e ".[llm]"      # LiteLLM judge
python -m pip install -e ".[all]"      # all optional integrations
```

## Quickstart: four stages

Run the distribution-aware pipeline:

```bash
dvmk run --config configs/pipeline/distribution_end_to_end.yaml
```

It writes:

```text
outputs/distribution_demo/
├── distribution/
│   ├── distribution_manifest.json
│   └── *.jsonl
├── evaluation/
│   ├── evaluation_vector.json
│   └── metric_results.json
├── valuation/value_results.json
├── pricing/payments.json
└── reports/report.md
```

Run the same stages separately:

```bash
# 1. Materialize named data sources and their provenance.
dvmk distribute \
  --config configs/distribution/minimal_multimodal.yaml \
  --output outputs/demo/distribution

# 2. Evaluate sources from the distribution manifest.
dvmk evaluate \
  --config configs/evaluation/multimodal_minimal.yaml \
  --distribution-manifest outputs/demo/distribution/distribution_manifest.json \
  --output outputs/demo/evaluation

# 3. Convert the evaluation vector into buyer/task-specific values.
dvmk value \
  --config configs/valuation/minimal_user_task_value.yaml \
  --eval-vector outputs/demo/evaluation/evaluation_vector.json \
  --output outputs/demo/valuation

# 4. Allocate the product and calculate payments.
dvmk price \
  --config configs/pricing/second_price_market.yaml \
  --values outputs/demo/valuation/value_results.json \
  --output outputs/demo/pricing
```

The original three-stage demo still works:

```bash
dvmk run --config configs/pipeline/minimal_end_to_end.yaml
```

## Distribution layer

The distribution layer accepts real datasets or distribution constructors, applies ordered shifts, creates named splits, and writes a portable manifest. Evaluation resolves JSONL paths relative to the manifest and verifies record counts and SHA-256 digests by default.

### Providers

| Provider | Purpose | Dependency |
|---|---|---|
| `dataset.local` | Disk or HTTP(S) JSONL, JSON, CSV, TSV, or text | core |
| `dataset.huggingface` | Hugging Face Hub/local builders, revisions, splits, streaming | `.[datasets]` |
| `dataset.sklearn` | Bundled sklearn datasets and OpenML | `.[dataops]` |
| `synthetic.parametric` | Statistical fields, correlated Gaussian groups, target relationships | core |
| `synthetic.sklearn` | Classification, regression, blobs, moons, and circles | `.[dataops]` |

Built-in parametric fields include categorical, Bernoulli, uniform, integer, normal, lognormal, exponential, beta, gamma, triangular, Poisson, sequence, UUID, and constants.

### Distribution shifts and splits

Transforms include filtering, sampling/bootstrap, label shift, covariate shift, missingness, measurement noise, label/concept noise, shuffling, and duplication. Splits include IID/random, stratified, group/domain, temporal/stream, and provider-defined splits.

Run the dependency-free shifted synthetic example:

```bash
dvmk distribute \
  --config configs/distribution/synthetic_shifted_tabular.yaml \
  --output outputs/demo/synthetic_distribution
```

Other executable examples are `empirical_text_bootstrap.yaml`, `sklearn_iris.yaml`, and `huggingface_local_json.yaml` under `configs/distribution/`. The latter two require their documented extras.

The implementation and survey of practices from Hugging Face Datasets, OpenML/scikit-learn, WILDS, DomainBed, Avalanche, and SDV are documented in [the distribution package guide](src/dvmk/distribution/README.md).

## Layer contracts

| Layer | Input | Main output | Next consumer |
|---|---|---|---|
| Distribution | dataset/provider YAML | `distribution_manifest.json` + JSONL | Evaluation |
| Evaluation | direct JSONL and/or distribution manifest | `evaluation_vector.json` | Valuation |
| Valuation | evaluation vector + buyer/task/rights/cost YAML | `value_results.json` | Pricing |
| Pricing | values + bid/supply/demand/mechanism YAML | `payments.json` | Application/reporting |

### Evaluation vector

An evaluation vector contains reusable quality scores, not a price and not a buyer-specific value:

```json
{
  "product_id": "demo_multimodal_pack",
  "metrics": {
    "text_diversity": 0.70,
    "image_format_quality": 0.95,
    "multimodal_integrity": 1.0
  }
}
```

### Valuation result

A valuator combines the vector with buyer/task weights, right bundles, multipliers, and adoption cost. Different buyers can assign different values to the same evaluated product.

### Pricing result

A mechanism receives values, bids, supply, demand, and mechanism parameters. It returns allocation, buyer payments, seller revenue, welfare, and diagnostics.

## Built-in minimal evaluation metrics

| Modality | Metric | Purpose |
|---|---|---|
| Text | `text.lexical_diversity` | Token variety in a text corpus. |
| Image | `image.metadata_quality` | Width, height, and format metadata. |
| Audio | `audio.metadata_quality` | Duration, sample rate, format, and channels. |
| Video | `video.motion_metadata` | Duration, fps, resolution, and motion metadata. |
| Multimodal | `multimodal.package_integrity` | Presence of required modalities. |

Additional optional metrics cover Cleanlab label issues, embedding MMD, LiteLLM judging, and raw-video analysis. See [evaluation documentation](src/dvmk/evaluation/README.md).

## Advanced valuation and pricing

Buyer requirements no longer need to live in the valuation YAML. The valuation runner imports JSON, YAML, JSONL/NDJSON, CSV, and TSV sources, merges multiple exports, supports dotted CSV columns for nested rights/cost contexts, and can restrict tasks to specific users. Files can be declared under `valuation.requirements` or appended with repeatable `--requirements` arguments.

The `valuation.reflective_symbolic` model learns an auditable degree-1/2 formal expression from rating and pairwise preference data. It jointly optimizes rating and Bradley-Terry ranking losses, applies elastic-net sparsity and monotonic constraints, then runs rule-based self-reflection over ranking accuracy, RMSE, monotonicity, and expression size. Optional LiteLLM `llm`/`hybrid` reflection can suggest a restricted JSON revision; generated source code is never executed.

```bash
dvmk value \
  --config configs/valuation/reflective_symbolic_value.yaml \
  --eval-vector examples/data/formal_value_evaluation.json \
  --output outputs/demo/reflective_value
```

Three research-oriented pricing implementations complement the existing auctions:

- `pricing.core_selecting_auction`: exact package winner determination, VCG starting payments, enumerated coalition/core constraints, and IR-capped payment uplift;
- `pricing.contextual_bandit_posted_price`: stateful disjoint-LinUCB posted pricing over a finite price grid;
- `pricing.proportional_share_procurement`: contribution-density selection and numeric critical payments under a hard acquisition budget.

Each produces property diagnostics and states its incentive and complexity limitations. See the detailed [valuation guide](src/dvmk/valuation/README.md) and [pricing guide](src/dvmk/pricing/README.md) for schemas, formulas, configuration, model-state reuse, research lineage, and validation advice.

## Market benchmark and long-horizon experiments

The benchmark runner consumes the unchanged valuation artifact and executes a
controlled Cartesian matrix of registered Pricing mechanisms, truthful/shaded or
explicit bid policies, ordered market rounds, and repetitions:

```bash
dvmk benchmark \
  --config configs/benchmark/phase_three_market_benchmark.yaml \
  --output outputs/demo/market_benchmark
```

It independently recomputes true-value and reported-bid welfare, payments,
revenue, utility, allocation coverage, and generic feasibility/IR/budget checks.
Stateful diagnostics such as `bandit_state` can be handed explicitly to the next
round, while sequence outputs record cumulative and discounted metrics. The
example produces 48 controlled runs and requires no optional dependency.

Outputs use `dvmk.market_benchmark/v1` plus JSONL run and sequence artifacts with
record counts and SHA-256 hashes. Generic checks deliberately return
not-applicable when the common protocol cannot identify a property; they do not
claim general truthfulness or equilibrium guarantees. See the complete
[benchmark guide](src/dvmk/benchmark/README.md).

## Stateful strategy simulation and audited analysis

Phase four adds a repeated-market policy simulator while keeping participant
abstraction intentionally small: buyer ID, valued products, registered strategy,
and explicit JSON state. Built-ins cover truthful bidding, fixed/adaptive
shading, epsilon-greedy shading, and budget pacing.

```bash
dvmk simulate \
  --config configs/simulation/phase_four_strategy_simulation.yaml \
  --output outputs/demo/market_simulation
```

Phase five verifies Benchmark artifact paths, hashes, and counts before producing
constraint-aware leaderboards, paired bootstrap comparisons, failure witnesses,
and end-to-end lineage:

```bash
dvmk analyze \
  --config configs/analysis/phase_five_market_analysis.yaml \
  --benchmark outputs/demo/market_benchmark/market_benchmark.json \
  --output outputs/demo/market_analysis
```

The simulator does not claim equilibrium or no-regret behavior, and statistical
intervals do not repair a biased experiment design. See the detailed
[simulation guide](src/dvmk/simulation/README.md),
[analysis guide](src/dvmk/analysis/README.md), and
[Chinese phase-four/five design](docs/research_phases4_5_CN.md).

## Local plugins

`--plugin-file` is repeatable and works with `distribute`, `evaluate`, `value`, `price`, `benchmark`, `simulate`, and `run`.

Distribution plugin:

```bash
dvmk distribute \
  --plugin-file plugins/distribution/example.py \
  --config configs/distribution/plugin_random.yaml \
  --output outputs/demo/plugin_distribution
```

Evaluation plugin:

```bash
dvmk evaluate \
  --plugin-file plugins/evaluation/custom_text_metric.py \
  --config configs/evaluation/plugin_text_count.yaml \
  --output outputs/demo/plugin_evaluation
```

Valuation plugin (run the quickstart evaluation command first):

```bash
dvmk value \
  --plugin-file plugins/valuation/task_fit_bonus.py \
  --config configs/valuation/plugin_task_fit_bonus.yaml \
  --eval-vector outputs/demo/evaluation/evaluation_vector.json \
  --output outputs/demo/plugin_valuation
```

Pricing plugin (run the quickstart valuation command first):

```bash
dvmk price \
  --plugin-file plugins/pricing/simple_posted_price.py \
  --config configs/pricing/plugin_simple_posted_price.yaml \
  --values outputs/demo/valuation/value_results.json \
  --output outputs/demo/plugin_pricing
```

See [plugins/README.md](plugins/README.md) for the extension contract.

## Add a built-in component

- Distribution provider: subclass `BaseDistribution`, return `DistributionBatch`, register with `register_distribution`, and add the import in `distribution/registry.py`.
- Evaluation metric: subclass `BaseMetric`, return `MetricResult`, and register with `register_metric`.
- Valuator: subclass `BaseValuator`, return `ValueResult`, and register with `register_valuator`.
- Pricing mechanism: subclass `BaseMarketMechanism`, return `PricingResult`, and register with `register_mechanism`.

Every component is selected by name from YAML. Adding one layer's component does not require editing the algorithms in another layer.

## Development and verification

```bash
python -m pip install -e ".[dev]"
pytest -q
ruff check src tests plugins
```

The test suite covers the legacy pipeline, the four-stage pipeline, deterministic construction, manifest integrity, real-dataset materialization, group/time splits, shifted synthetic data, and plugin loading.

## Data governance

DVMK does not redistribute third-party catalog datasets. Before downloading, transforming, evaluating, or pricing data, verify its license, access terms, consent basis, privacy/security requirements, retention policy, and whether resale or derived distribution is allowed. A reproducible manifest is provenance evidence, not legal authorization.

## License

MIT License. See [LICENSE](LICENSE).
