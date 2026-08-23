# Data Distribution Package

This package is the upstream layer of DVMK. It turns a real dataset, catalog entry, or reproducible distribution constructor into named JSONL sources plus a `distribution_manifest.json`. Evaluation consumes that manifest; valuation and pricing continue to consume the established downstream artifacts.

```text
dataset / constructor
  -> provider
  -> ordered shift transforms
  -> split constructor
  -> distribution_manifest.json + *.jsonl
  -> evaluation -> valuation -> pricing
```

## Public contract

Each provider subclasses `BaseDistribution`, is registered by name, and returns a `DistributionBatch(records, metadata)`. The runner writes this portable manifest shape:

```json
{
  "schema_version": "dvmk.distribution/v1",
  "distribution_id": "example",
  "seed": 42,
  "sources": {
    "train": {
      "path": "train.jsonl",
      "record_count": 100,
      "sha256": "...",
      "provider": "dataset.local"
    }
  }
}
```

Paths are relative to the manifest, so the directory can be moved as one artifact. Evaluation checks record counts and SHA-256 by default. The manifest contains provenance and schema information, but deliberately does not serialize arbitrary constructor parameters that may contain credentials.

## Built-in providers

| Provider | Source | Dependency | Notes |
|---|---|---|---|
| `dataset.local` | JSONL/JSON/CSV/TSV/text on disk or HTTP(S) | core | Field mapping, type inference, selection, limit, optional input SHA-256. |
| `dataset.huggingface` | Hugging Face Hub or a local dataset builder | `.[datasets]` | Split, revision, streaming and bounded materialization. |
| `dataset.sklearn` | Bundled scikit-learn datasets or OpenML | `.[dataops]` | Iris, wine, breast cancer, digits, diabetes, Linnerud, or OpenML name/id. |
| `synthetic.parametric` | Statistical distribution constructor | core | Categorical, Bernoulli, uniform, integer, normal, lognormal, exponential, beta, gamma, triangular, Poisson, sequence and UUID fields; correlated Gaussian groups; linear/threshold/logistic targets. |
| `synthetic.sklearn` | scikit-learn sample generators | `.[dataops]` | Classification, regression, blobs, moons and circles. |

## Shift transforms

Transforms run in YAML order and are recorded in the manifest:

- `filter`, `sample`, and `bootstrap` construct empirical subsets or bootstrap distributions.
- `label_shift` resamples to requested class proportions.
- `covariate_shift` performs exponential-tilt importance resampling toward high or low values.
- `missingness` creates configurable MCAR-style missing values.
- `missingness` also supports mechanism-labelled MAR and MNAR experiments. MAR can
  condition the probability on a field/value or threshold; MNAR can depend on the
  hidden target field or selected values. The mechanism and effective parameters
  are recorded in the audit trail.
- `assign_groups` / `supplier_partition` assigns IID groups or draws a
  Dirichlet/label-skew allocation. Use this for supplier, site, domain, or
  ownership heterogeneity before a group split.
- `cross_group_overlap` creates controlled copies in another group. Copies carry
  private parent lineage only while transforms run, so overlap and duplication
  leakage can be measured without exposing benchmark bookkeeping to evaluation.
- `exact_overlap` / `redundancy` create exact repeated rows; `near_duplicate`
  creates bounded near-copies, with optional numeric Gaussian
  perturbations or explicit field replacements, for deduplication and repeated-
  sale experiments.
- `long_tail` / `longtail` resamples categories according to a Zipf-like rank
  exponent. This is useful for head--tail coverage and rare-class pricing studies.
- `drift` / `concept_drift` labels gradual, abrupt, or recurring temporal regimes
  in a configurable regime field while retaining the input order.
- `numeric_noise` / `measurement_noise` adds Gaussian measurement corruption.
- `label_noise` / `concept_shift` changes the conditional target labels.
- `shuffle` and `duplicate` support ordering and duplication studies.

The built-in shifts are transparent benchmark constructors, not substitutes for a domain-specific causal model. For a production study, record why the chosen transformation represents a plausible deployment change.

## Split constructors

| Method | Intended practice |
|---|---|
| `random` / `iid` | Ordinary IID train/validation/test splits. |
| `stratified` | Preserve label proportions in each split. |
| `group` / `domain` | Keep hospitals, users, sites, regions, or other domains disjoint. |
| `temporal` / `stream` | Sort by time, then create past/future or continual-learning experiences without leakage. |
| `predefined` | Preserve the split field supplied by a benchmark or data provider. |
| `views` / `complementary_views` | Materialize multiple feature views of the same records. Each view retains configured IDs and a `view_id`; views may be evaluated separately or jointly. |

`output_names` can map split names directly to evaluation source names. Without it, a source such as `credit` produces `credit.train`, `credit.validation`, and `credit.test`.

## Configuration

```yaml
distribution:
  id: example_distribution
  seed: 42
  output_dir: outputs/example/distribution
  sources:
    - id: customers
      provider: dataset.local
      params:
        path: data/customers.csv
      transforms:
        - type: label_shift
          field: churned
          proportions: {false: 0.7, true: 0.3}
      split:
        method: group
        field: account_id
        ratios: {train: 0.8, test: 0.2}
      oracle:
        enabled: true
```

### Research oracle artifacts

The optional `oracle` setting produces one sidecar JSON artifact per materialized
source under `oracle/`. It uses schema `dvmk.distribution_oracle/v1` and contains
the ordered transform trace, split information, and row-level lineage (including
overlap parents, groups, regimes, and missing fields). The public JSONL remains
free of private `_dvmk_*` fields, and evaluation does not read the oracle by
default. This separation makes it possible to publish a benchmark input while
retaining a trusted answer key for leakage, provenance, and mechanism analysis.

For example, a complementary-view benchmark can be expressed as:

```yaml
distribution:
  id: complementary_views
  seed: 42
  oracle: {enabled: true}
  sources:
    - id: offers
      provider: synthetic.parametric
      params: {num_rows: 100, fields: {record_id: {distribution: sequence}}}
      transforms:
        - type: assign_groups
          field: supplier_id
          values: [supplier_a, supplier_b]
          method: dirichlet
          concentration: 0.5
        - type: cross_group_overlap
          group_field: supplier_id
          overlap_rate: 0.1
        - type: drift
          field: timestamp
          regimes: [early, middle, late]
          mode: gradual
      split:
        method: complementary_views
        views:
          image: {fields: [image, label]}
          text: {fields: [text, label]}
```

Oracle files are benchmark metadata, not additional data inputs or a replacement
for the `Distribution → Evaluation → Valuation → Pricing` contracts. They should
be access-controlled or omitted when publishing a challenge dataset.

Run it with:

```bash
dvmk distribute --config configs/distribution/minimal_multimodal.yaml
```

Consume the result directly:

```bash
dvmk evaluate \
  --config configs/evaluation/multimodal_minimal.yaml \
  --distribution-manifest outputs/demo/distribution/distribution_manifest.json \
  --output outputs/demo/evaluation
```

The complete example is `configs/pipeline/distribution_end_to_end.yaml`.

Additional ready-to-run distributions:

| Config | Demonstrates |
|---|---|
| `configs/distribution/empirical_text_bootstrap.yaml` | An empirical distribution learned by bootstrap-resampling a real local dataset. |
| `configs/distribution/synthetic_shifted_tabular.yaml` | Parametric fields, target relationship, corruption, and stratified splits. |
| `configs/distribution/phase_two_research.yaml` | Supplier/label-skew groups, cross-group overlap, long-tail resampling, MAR missingness, gradual drift, complementary views, and an optional oracle. |
| `configs/distribution/sklearn_iris.yaml` | A real dataset from the scikit-learn catalog (`.[dataops]`). |
| `configs/distribution/huggingface_local_json.yaml` | The Hugging Face loader contract without a network download (`.[datasets]`). |

## Open-source practice survey

The layer intentionally combines practices that otherwise live in separate ecosystems:

- [Hugging Face Datasets](https://github.com/huggingface/datasets) provides catalog-backed, multi-format, multi-modal and streaming dataset loading. DVMK keeps this optional and materializes its output into the same local contract as every other provider.
- [OpenML](https://github.com/openml/openml-python) and [scikit-learn datasets](https://scikit-learn.org/stable/api/sklearn.datasets.html) demonstrate reproducible catalog lookup and classic `make_classification` / `make_regression`-style constructors.
- [WILDS](https://github.com/p-lambda/wilds) treats real-world distribution shifts and official dataset splits as first-class benchmark data. This motivates manifest provenance and `predefined`, group/domain, and temporal splits.
- [DomainBed](https://github.com/facebookresearch/DomainBed) organizes examples by domain and evaluates on held-out domains. This motivates leakage-safe group/domain splitting.
- [Avalanche](https://github.com/ContinualAI/avalanche) represents continual-learning benchmarks as ordered experience streams. This motivates temporal/stream splits.
- [SDV](https://github.com/sdv-dev/SDV) learns synthetic tabular distributions from real data and enforces metadata/constraints. DVMK does not reimplement its models; SDV output can enter through `dataset.local`, while the lightweight parametric constructor covers dependency-free experiments.

These projects remain independent optional sources; DVMK does not redistribute their datasets or imply that all catalog entries share one license. Users must review source licenses, access conditions, privacy requirements, and terms before materialization or resale.

## Add a provider plugin

```python
from dvmk.distribution.base import BaseDistribution, DistributionBatch
from dvmk.distribution.registry import register_distribution


@register_distribution("plugin.dataset.example")
class ExampleDistribution(BaseDistribution):
    name = "plugin.dataset.example"

    def __init__(self, rows=10):
        self.rows = int(rows)

    def generate(self, *, rng, context=None):
        return DistributionBatch(
            records=[{"x": rng.random()} for _ in range(self.rows)],
            metadata={"source_kind": "plugin"},
        )
```

Load it with repeatable `--plugin-file`:

```bash
dvmk distribute \
  --plugin-file plugins/distribution/example.py \
  --config configs/distribution/plugin_random.yaml
```
