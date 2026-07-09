# Audio Evaluation Metrics

This directory contains audio-specific evaluation functions. The minimal implementation, `metadata_quality.py`, reads JSONL metadata records and checks whether each audio item has usable duration, sample rate, file format, and channel metadata.

Production extensions can replace or complement this metric with ffprobe/soundfile loading, SNR estimation, DNSMOS, STOI, ASR transcript quality, timestamp error, speaker diarization error, privacy detection, and license-chain checks. All implementations should return `MetricResult` so they can be aggregated into the shared evaluation vector.
