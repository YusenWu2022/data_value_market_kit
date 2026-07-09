# Text Evaluation Metrics

This directory contains text-specific evaluation functions. The minimal implementation, `lexical_diversity.py`, computes a dependency-free type-token diversity score from JSONL text records.

Production extensions can add repetition and template detection, perplexity bands, grammar quality, discourse coherence, information density, entity and relation richness, factual verifiability, PII detection, safety filters, and text-label semantic consistency. Each metric is registered by name and can be selected from YAML.
