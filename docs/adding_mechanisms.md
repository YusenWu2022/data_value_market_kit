# Adding Pricing Mechanisms

For the full executable walkthrough, see **README case C3**: [`C3 · Add a Mechanism`](../README.md#case-c3).

A mechanism implements:

```python
run(values, bids, supply, demand, market_context) -> PricingResult
```

Every maintained mechanism should report allocation, buyer payments, seller revenue, welfare, and mechanism-specific diagnostics. A research contribution should also state its market assumptions, capacity/demand model, incentive/property claims, and solver complexity.

Use `--plugin-file` for early experiments; move stable mechanisms to `src/dvmk/pricing/mechanisms/` and import them from `import_builtin_mechanisms()`.
