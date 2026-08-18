# Local plugins

`plugins/` is the fast path for testing an extension without editing `src/dvmk`.

The repository ships three concrete plugin patterns:

```text
plugins/evaluation/custom_text_metric.py
plugins/evaluation/avg_text_length.py
plugins/valuation/task_fit_bonus.py
plugins/pricing/simple_posted_price.py
```

The CLI loads one or more plugin files before a run:

```bash
dvmk evaluate \
  --plugin-file plugins/evaluation/custom_text_metric.py \
  --config configs/evaluation/plugin_text_count.yaml \
  --output outputs/demo/plugin_text_count
```

A plugin file only needs to use the appropriate decorator:

- `register_metric`
- `register_valuator`
- `register_mechanism`

Use local plugins for experiments and early collaboration. When an extension becomes a maintained built-in component, move it under `src/dvmk/...`, import it from the appropriate `import_builtin_*()` function, add tests/configs, and submit it as a normal core contribution.

See the root `README.md` cases C1-C4 for complete examples.
