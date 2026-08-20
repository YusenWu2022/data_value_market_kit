# Adding Distribution Providers

Start with a local plugin so the provider can be tested without editing the core registry.

1. Subclass `BaseDistribution`.
2. Give the provider a stable registry name.
3. Accept all configuration in `__init__`.
4. Use the runner-provided `random.Random` instance; do not create an unseeded global RNG.
5. Return JSON-serializable records and non-sensitive provenance in `DistributionBatch`.
6. Run it through a YAML config and assert manifest counts, hashes, fields, and downstream evaluation compatibility.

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

The repository's executable example is `plugins/distribution/example.py` with `configs/distribution/plugin_random.yaml`.

When promoting a provider into core, place it in `src/dvmk/distribution/providers/`, import it from `import_builtin_distributions()`, and add its optional dependencies to a named extra. Catalog adapters must expose dataset identity, split, and revision when available. Remote adapters should support bounded materialization and must not write credentials into the manifest.
