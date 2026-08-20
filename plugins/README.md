# Local plugins

`plugins/` is the fast path for testing an extension without editing `src/dvmk`.

The repository ships one executable pattern for each layer:

```text
plugins/distribution/example.py
plugins/evaluation/custom_text_metric.py
plugins/evaluation/avg_text_length.py
plugins/valuation/task_fit_bonus.py
plugins/pricing/simple_posted_price.py
```

The CLI loads one or more plugin files before a command. `--plugin-file` is repeatable.

```bash
dvmk distribute \
  --plugin-file plugins/distribution/example.py \
  --config configs/distribution/plugin_random.yaml \
  --output outputs/demo/plugin_distribution

dvmk evaluate \
  --plugin-file plugins/evaluation/custom_text_metric.py \
  --config configs/evaluation/plugin_text_count.yaml \
  --output outputs/demo/plugin_evaluation
```

A plugin file uses the appropriate public decorator:

- `register_distribution`
- `register_metric`
- `register_valuator`
- `register_mechanism`

Use local plugins for experiments and early collaboration. When an extension becomes a maintained built-in component, move it under the matching `src/dvmk/<layer>/` package, import it from the appropriate `import_builtin_*()` function, and add a config, tests, and documentation.

The root [README](../README.md#local-plugins) contains runnable commands for all four plugin types.
