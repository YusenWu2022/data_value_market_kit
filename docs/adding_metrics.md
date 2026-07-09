# Adding Metrics

A metric is a class that inherits from `BaseMetric` and returns `MetricResult`.

Steps:

1. Add a new Python file under `src/dvmk/evaluation/<modality>/` or `plugins/evaluation/`.
2. Register the class with `@register_metric("namespace.metric_name")`.
3. Add the metric name and parameters to an evaluation YAML file.
4. Run `dvmk evaluate`.

Metrics should return normalized values when possible. Values should usually lie in `[0, 1]`, where larger is better. If a raw metric is naturally a risk or error rate, either invert it in the metric implementation or clearly document it.
