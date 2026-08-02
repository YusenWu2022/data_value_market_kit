# Valuation Package

This package contains user/task-specific value functions. A valuator receives an evaluation vector, a buyer profile, a task context, a rights bundle, and adoption cost parameters. It returns a scalar value and component explanations.


### `valuation.distribution_preview_value`

Converts a preview-distribution fit metric, such as `distribution_fit_mmd`, into a user/task-specific value scalar.

```text
value = base_price
        * distribution_fit
        * quality_anchor
        * user_multiplier
        * task_multiplier
        * rights_multiplier
        - adoption_cost
