# Adding Valuation Functions

A valuator converts an evaluation vector into a user/task-specific scalar value.

Steps:

1. Subclass `BaseValuator`.
2. Register it with `@register_valuator("valuation.my_method")`.
3. Define buyer profiles, task weights, right multipliers, and costs in YAML.
4. Run `dvmk value`.

A good valuation function should expose its components. For example, the final value can be decomposed into base quality, task fit, novelty, rights multiplier, and adoption cost.
