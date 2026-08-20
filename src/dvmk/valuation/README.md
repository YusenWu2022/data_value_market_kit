# Valuation Package

The valuation layer turns a reusable evaluation vector into buyer/task-specific value. It keeps three inputs separate: measured product metrics, imported buyer requirements and preferences, and an explicit value function. The output records the monetary value, intermediate components, and an explanation suitable for audit.

## Run the valuation layer

Inline YAML remains supported:

```bash
dvmk value \
  --config configs/valuation/minimal_user_task_value.yaml \
  --eval-vector outputs/demo/evaluation/evaluation_vector.json \
  --output outputs/demo/valuation
```

External requirements can be declared in YAML or added at runtime. `--requirements` is repeatable:

```bash
dvmk value \
  --config configs/valuation/reflective_symbolic_value.yaml \
  --eval-vector examples/data/formal_value_evaluation.json \
  --requirements exports/latest_buyers.csv \
  --requirements exports/latest_preferences.jsonl \
  --output outputs/reflective_value
```

Paths in `valuation.requirements` are relative to the valuation YAML. Paths supplied on the command line are resolved from the current working directory.

## Requirement import formats

The core loader supports JSON, YAML, JSONL/NDJSON, CSV, and TSV without pandas. All formats normalize to `users`, `tasks`, `preferences`, `rights_bundle`, and `cost_context`.

| Format | Recommended shape | Notes |
|---|---|---|
| JSON/YAML | canonical object with `users`, `tasks`, and `preferences` | Best for nested structures |
| JSONL/NDJSON | one typed record per line | Best for append-only preference logs |
| CSV/TSV | `record_type` plus entity columns | Dotted columns create nested objects |

Canonical JSON or YAML:

```yaml
users:
  - user_id: buyer_a
    value_multiplier: 1.1
tasks:
  - task_id: train
    task_multiplier: 1.2
preferences:
  - metrics: {accuracy: 0.91, coverage: 0.82}
    rating: 8.5
rights_bundle: {multiplier: 1.0}
cost_context: {adoption_cost: 300}
```

Typed JSONL:

```jsonl
{"record_type":"user","user_id":"buyer_a","value_multiplier":1.1}
{"record_type":"task","task_id":"train","task_multiplier":1.2}
{"record_type":"preference","preferred":{"accuracy":0.9},"rejected":{"accuracy":0.5}}
```

CSV with nested context:

```csv
record_type,user_id,value_multiplier,rights_bundle.multiplier,cost_context.adoption_cost
user,buyer_a,1.1,1.05,300
```

For nonstandard exports, map source headers to canonical headers:

```yaml
requirements:
  - path: ../../exports/demand.csv
    format: csv
    column_mapping:
      buyer: user_id
      scenario: task_id
      type: record_type
```

Sources are merged in declaration order; later records with the same `user_id` or `task_id` update earlier records. Inline YAML is applied last. A task can set `user_id` or `user_ids`, and a user can set `task_ids`, to replace the default users-by-tasks Cartesian product with explicit assignments. User/task `rights_bundle` and `cost_context` override their global equivalents.

## Preference observation schemas

`valuation.reflective_symbolic` accepts ratings and pairwise comparisons in the same file.

Rating:

```yaml
- user_id: buyer_a
  task_id: train
  metrics: {accuracy: 0.93, coverage: 0.78, freshness: 0.88}
  rating: 9.1
```

Pairwise comparison:

```yaml
- user_id: buyer_a
  preferred: {accuracy: 0.93, coverage: 0.78}
  rejected: {accuracy: 0.81, coverage: 0.72}
```

The equivalent `left`/`right`/`choice` schema is supported. `choice` accepts `left`, `right`, `a`, `b`, `1`, `2`, and ignores `tie`/`equal`/`0`. Metric names are discovered from the observations; missing metrics evaluate to zero, so production exports should use a consistent metric schema.

## Built-in value functions

### `valuation.weighted_user_task`

Transparent weighted quality:

```text
quality = sum(weight_m * metric_m) / sum(abs(weight_m))
value = max(0, base_price * quality * user_multiplier * rights_multiplier - adoption_cost)
```

Use this when task owners can state metric weights directly.

### `valuation.distribution_preview_value`

Converts a preview/reference distribution-fit metric into value:

```text
value = max(0,
    base_price * distribution_fit * quality_anchor
    * user_multiplier * task_multiplier * rights_multiplier
    - adoption_cost
)
```

Use this when buyers provide a reference distribution or embedding sample.

### `valuation.reflective_symbolic`

This valuator mines a formal nonlinear value expression from ratings and pairwise preferences. It is dependency-free in `reflection_mode: rules`; LiteLLM is only required for `llm` or `hybrid` reflection.

The learner performs:

1. Metric discovery and a degree-1 or degree-2 polynomial basis, including squares and cross-metric interactions.
2. Joint optimization of normalized rating loss and Bradley-Terry pairwise ranking loss.
3. Elastic-net regularization, deterministic term pruning, and optional increasing/decreasing constraints.
4. Multiple self-reflection rounds. Each round audits ranking accuracy, rating RMSE, monotonicity, and active expression complexity. Rule reflection removes nonlinear terms that fail monotonicity audits and reduces the learning rate when an iteration does not improve.
5. Conversion of standardized parameters back into a formal raw-metric expression, such as `sigmoid(c + w1*accuracy + w2*coverage + w3*accuracy*coverage)`.

The learned score is then combined with rights, buyer/task multipliers, base price, and adoption cost. The expression and fit audit appear in every result; the full `formal_value_model` includes all reflection rounds.

Core parameters:

```yaml
value_function:
  name: valuation.reflective_symbolic
  params:
    base_price: 20000
    degree: 2
    max_terms: 30
    steps: 600
    learning_rate: 0.04
    l1: 0.002
    l2: 0.01
    pairwise_weight: 1.0
    rating_weight: 1.0
    reflection_rounds: 3
    reflection_mode: rules
    output_transform: sigmoid
    monotonicity:
      accuracy: increasing
      privacy_risk: decreasing
```

Set `segment_by: user_id` or `task_id` to fit a local expression when a segment has at least `min_segment_observations`; sparse segments use the audited global model.

## Optional LLM self-reflection

Install the optional integration and choose a LiteLLM model identifier:

```bash
python -m pip install -e ".[llm]"
```

```yaml
reflection_mode: hybrid
llm_model: your-provider/your-model
llm_temperature: 0
```

At each round, the LLM sees the current formal expression and aggregate audit. It may return only a JSON object containing `remove_terms`, `monotonicity`, and `rationale`. The implementation filters unknown keys and never evaluates Python or model-generated source. `hybrid` retains deterministic rule reflection; `llm` uses only the model proposal layer.

LLM reflection is an optional hypothesis-revision assistant, not evidence that the discovered function is causally correct. Before sending preference logs to a hosted model, remove personal/sensitive fields and review the provider's retention terms. Pin the provider/model, store the returned reflection history, and keep temperature zero for reproducible experiments.

## Output and validation

`value_results.json` includes:

```text
product_id
values[]
  product_id / user_id / task_id / value / currency
  components
  explanation.formal_expression
requirements
formal_value_model
```

Recommended validation before using a learned function for pricing:

- hold out users, time periods, or preference pairs and report ranking accuracy;
- check monotonicity and counterfactual sensitivity over the deployment metric range;
- compare global and segmented expressions for instability;
- ensure ratings use a consistent scale and do not mix utility with strategic bids;
- treat extrapolation outside the observed metric range as unsafe;
- version the preference export, config, model report, and evaluation vector together.

The complete dependency-free example is `configs/valuation/reflective_symbolic_value.yaml`, with sample CSV, JSONL, and YAML files under `examples/requirements/`.
