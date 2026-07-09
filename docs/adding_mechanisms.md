# Adding Pricing Mechanisms

A pricing mechanism converts values and bids into allocation and payment.

Steps:

1. Subclass `BaseMarketMechanism`.
2. Register it with `@register_mechanism("pricing.my_mechanism")`.
3. Define market supply, demand, reserve prices, and bid construction in YAML.
4. Run `dvmk price`.

Mechanisms should report diagnostics such as individual rationality, revenue, welfare, unallocated products, and budget violations when relevant.
