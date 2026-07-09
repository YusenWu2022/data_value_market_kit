# Multimodal Evaluation Metrics

This directory contains cross-modal evaluation functions. The minimal implementation, `package_integrity.py`, checks whether each product item contains the required modalities and complete metadata.

Production extensions can add audio-text alignment, video-text alignment, video-audio synchronization, package-level provenance, license consistency, derivative product relations, and certification completeness. These metrics are especially important when the same semantic unit can be sold as raw video, audio, transcript, caption, key frames, or synchronized multimodal package.
