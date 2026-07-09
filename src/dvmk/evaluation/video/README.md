# Video Evaluation Metrics

This directory contains video-specific evaluation functions. The minimal implementation, `motion_metadata.py`, approximates video usability from clip duration, frame rate, resolution, and a precomputed motion score stored in JSONL metadata.

Production extensions can add ffprobe decoding checks, broken-frame detection, scene segmentation, video-text alignment, temporal consistency, optical-flow motion value, tracking stability, event completeness, physical plausibility, watermark and black-frame detection, safety review, and task adaptivity. Video metrics are often clip-level first and then aggregated to the product level.
