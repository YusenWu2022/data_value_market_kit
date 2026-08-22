# Evaluation Package

This package contains modality-specific metric implementations. Each metric receives data records and returns a `MetricResult`. The runner aggregates the results into an evaluation vector that can be reused by multiple valuation functions.

Fine-grained `sample` / `group` / `source` / `window` score artifacts, cached task-utility evaluation, artifact schemas, and multi-task Pricing compatibility are documented in [the phase-one research interfaces](../../../docs/research_interfaces_phase1.md).

Subdirectories:

- `text`: text corpus and label consistency metrics.
- `image`: image metadata and visual quality metrics.
- `audio`: audio format and signal quality metrics.
- `video`: video clip, motion, temporal, and alignment metrics.
- `multimodal`: cross-modal package integrity and synchronization metrics.

## Optional Data-Centric and Semantic Metrics

The evaluation package also includes optional cross-modal metrics.

### `common.cleanlab_label_quality`

Uses cleanlab to detect likely label issues from `label` and `pred_probs` fields. It returns the average label quality score and reports the detected label issue rate.

### `common.embedding_mmd_preview`

Compares preview-sample embeddings against a reference distribution using an RBF-kernel MMD score. This is useful for supplier preview evaluation, domain-fit analysis, and distribution-level data valuation.

### `common.litellm_semantic_judge`

Uses LiteLLM as a provider-agnostic LLM backend for semantic data quality checks. It is intended for sampled review of high-value or hard-to-score fields such as caption usefulness, task fit, documentation completeness, and compliance explanations.
