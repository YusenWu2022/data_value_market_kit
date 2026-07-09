# Data Value Market Kit Documentation

This documentation explains the design of Data Value Market Kit, a reference repository for a three-stage data market pipeline: evaluation, valuation, and pricing.

## Main ideas

- Evaluation produces reusable modality-aware metric vectors.
- Valuation converts metric vectors into buyer/task-specific value scalars.
- Pricing runs explicit market mechanisms to produce allocation and payment.

## Directory map

- `src/dvmk/core`: shared data types, config loading, artifact writing, and pipeline orchestration.
- `src/dvmk/evaluation`: base classes, registry, runner, and modality-specific metrics.
- `src/dvmk/valuation`: value functions and user/task context models.
- `src/dvmk/pricing`: market mechanisms, bids, allocations, payments, and diagnostics.
- `configs`: YAML files that define reproducible runs.
- `examples`: small manifests used by the minimal demo.
- `plugins`: examples for out-of-tree extensions.
