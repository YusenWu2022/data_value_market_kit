# Evaluation, Valuation, and Pricing

## Evaluation

Evaluation measures data properties that are useful before choosing a buyer or a market mechanism. Examples include format validity, safety compliance, annotation quality, semantic consistency, diversity, freshness, scale sufficiency, and model adaptivity.

The output is an evaluation vector. It should be reproducible and auditable. It should not directly encode a final price.

## Valuation

Valuation is user-specific and task-specific. It receives an evaluation vector and context such as task type, buyer profile, right bundle, and adoption cost. It returns a scalar value for that user.

The same product can have different values for different users. A video pack may be highly valuable to a text-to-video training team but much less valuable to a tabular forecasting team.

## Pricing

Pricing uses values, bids, supply, demand, reserve prices, and strategic market rules to compute allocation and payment. Pricing is not the same as valuation. A product may have high value but a low transaction price if demand is weak or rights are limited. Conversely, scarcity and exclusivity may create a premium.
