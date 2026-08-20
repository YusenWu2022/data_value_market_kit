# Data Value Market Kit Documentation

The root [`README.md`](../README.md) is the primary operational guide. It is organized by concrete user and contributor cases rather than by package internals.

Start there if you want to:

- run the full Distribution → Evaluation → Valuation → Pricing pipeline;
- materialize local, catalog-backed, or synthetic data distributions;
- bring your own JSONL data;
- run only one stage;
- compare market mechanisms;
- add a distribution provider, metric, valuator, or mechanism;
- test a local plugin without editing core;
- contribute a reproducible experiment;
- extend DVMK toward data-market benchmarks, LLM-evolved valuation, simulation, or long-horizon trading.

Useful architecture artifacts:

- [`assets/dvmk_architecture.svg`](assets/dvmk_architecture.svg) — editable vector diagram;
- [`dvmk_architecture.mmd`](dvmk_architecture.mmd) — Mermaid source;
- [`index.html`](index.html) — static GitHub Pages homepage.

Contributor guides:

- [`adding_distributions.md`](adding_distributions.md)
- [`adding_metrics.md`](adding_metrics.md)
- [`adding_valuators.md`](adding_valuators.md)
- [`adding_mechanisms.md`](adding_mechanisms.md)
