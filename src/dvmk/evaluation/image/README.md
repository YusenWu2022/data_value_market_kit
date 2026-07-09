# Image Evaluation Metrics

This directory contains image-specific evaluation functions. The minimal implementation, `metadata_quality.py`, checks resolution and format metadata in JSONL records.

Production extensions can add visual clarity, exposure, noise, watermark detection, duplicate detection, authenticity checks, object/label consistency, privacy detection, OCR-based safety checks, and image-text alignment. These metrics should remain independent from buyer-specific valuation so the same image evaluation vector can serve multiple downstream pricing contexts.
