# Evaluation Package

This package contains modality-specific metric implementations. Each metric receives data records and returns a `MetricResult`. The runner aggregates the results into an evaluation vector that can be reused by multiple valuation functions.

Subdirectories:

- `text`: text corpus and label consistency metrics.
- `image`: image metadata and visual quality metrics.
- `audio`: audio format and signal quality metrics.
- `video`: video clip, motion, temporal, and alignment metrics.
- `multimodal`: cross-modal package integrity and synchronization metrics.
