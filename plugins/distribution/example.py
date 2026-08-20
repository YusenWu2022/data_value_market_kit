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
