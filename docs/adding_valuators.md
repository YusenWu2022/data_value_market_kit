# Adding Valuation Functions

For a complete plugin-to-core example, see **README case C2**: [`C2 · Add a Valuator`](../README.md#case-c2).

A valuator implements `BaseValuator.value(...)` and converts:

```text
evaluation_vector
+ buyer context
+ task context
+ rights bundle
+ cost context
-> ValueResult
```

Prototype with a local plugin first, expose important intermediate quantities in `components`, add boundary tests, and move the implementation into `src/dvmk/valuation/value_functions/` only when the API is stable.
