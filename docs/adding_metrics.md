# Adding Metrics

For the complete executable walkthrough, see **README case C1**: [`C1 · Add a Metric`](../README.md#case-c1).

Recommended workflow:

1. Prototype under `plugins/evaluation/` with `@register_metric(...)`.
2. Create a YAML config under `configs/evaluation/`.
3. Run it with `dvmk evaluate --plugin-file ...`.
4. Check both `evaluation_vector.json` and `metric_results.json`.
5. Add unit tests for normal and edge cases.
6. When stable, move the metric under `src/dvmk/evaluation/<modality>/` and import it from `import_builtin_metrics()`.

Metrics should document their input fields, score direction, normalization, optional dependencies, and skipped/error behavior.
