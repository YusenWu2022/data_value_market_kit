"""Dependency-free baseline strategies for repeated data markets."""

from __future__ import annotations

import math

from .base import BaseBidStrategy, StrategyDecision
from .registry import register_strategy


def _nonnegative_finite(value: float, label: str) -> float:
    result = float(value)
    if not math.isfinite(result) or result < 0:
        raise ValueError(f"{label} must be finite and non-negative")
    return result


@register_strategy("strategy.truthful")
class TruthfulStrategy(BaseBidStrategy):
    name = "strategy.truthful"

    def decide(self, *, true_value, state, observation, rng, context):
        return StrategyDecision(
            bid_value=max(0.0, float(true_value)),
            state=dict(state),
            diagnostics={"policy": "truthful"},
        )


@register_strategy("strategy.fixed_shading")
class FixedShadingStrategy(BaseBidStrategy):
    name = "strategy.fixed_shading"

    def __init__(self, shading: float = 0.8):
        self.shading = _nonnegative_finite(shading, "shading")

    def decide(self, *, true_value, state, observation, rng, context):
        return StrategyDecision(
            bid_value=max(0.0, float(true_value)) * self.shading,
            state=dict(state),
            diagnostics={"policy": "fixed_shading", "shading": self.shading},
        )


@register_strategy("strategy.adaptive_shading")
class AdaptiveShadingStrategy(BaseBidStrategy):
    """Raise bids after rejection and shade more after acceptance."""

    name = "strategy.adaptive_shading"

    def __init__(
        self,
        initial_shading: float = 0.8,
        step: float = 0.05,
        min_shading: float = 0.1,
        max_shading: float = 1.2,
    ):
        self.initial_shading = _nonnegative_finite(initial_shading, "initial_shading")
        self.step = _nonnegative_finite(step, "step")
        self.min_shading = _nonnegative_finite(min_shading, "min_shading")
        self.max_shading = _nonnegative_finite(max_shading, "max_shading")
        if self.min_shading > self.max_shading:
            raise ValueError("min_shading cannot exceed max_shading")

    def decide(self, *, true_value, state, observation, rng, context):
        shading = float(state.get("shading", self.initial_shading))
        shading = max(self.min_shading, min(self.max_shading, shading))
        return StrategyDecision(
            bid_value=max(0.0, float(true_value)) * shading,
            state={**state, "shading": shading},
            diagnostics={"policy": "adaptive_shading", "shading": shading},
        )

    def observe(self, *, state, observation, context):
        shading = float(state.get("shading", self.initial_shading))
        if observation.get("accepted"):
            shading -= self.step
        else:
            shading += self.step
        return {**state, "shading": max(self.min_shading, min(self.max_shading, shading))}


@register_strategy("strategy.epsilon_greedy_shading")
class EpsilonGreedyShadingStrategy(BaseBidStrategy):
    """Learn the utility of a finite set of bid multipliers."""

    name = "strategy.epsilon_greedy_shading"

    def __init__(self, arms: list[float] | None = None, epsilon: float = 0.1):
        self.arms = [_nonnegative_finite(value, "shading arm") for value in (arms or [0.5, 0.8, 1.0])]
        if not self.arms:
            raise ValueError("epsilon-greedy strategy requires at least one arm")
        self.epsilon = float(epsilon)
        if not 0 <= self.epsilon <= 1:
            raise ValueError("epsilon must be in [0, 1]")

    def decide(self, *, true_value, state, observation, rng, context):
        counts = [int(value) for value in state.get("counts", [0] * len(self.arms))]
        rewards = [float(value) for value in state.get("rewards", [0.0] * len(self.arms))]
        if len(counts) != len(self.arms) or len(rewards) != len(self.arms):
            raise ValueError("epsilon-greedy state dimension does not match arms")
        unexplored = [index for index, count in enumerate(counts) if count == 0]
        if unexplored:
            arm_index = unexplored[0]
            mode = "forced_exploration"
        elif rng.random() < self.epsilon:
            arm_index = rng.randrange(len(self.arms))
            mode = "epsilon_exploration"
        else:
            means = [reward / count for reward, count in zip(rewards, counts)]
            arm_index = max(range(len(self.arms)), key=lambda index: (means[index], -index))
            mode = "greedy"
        counts[arm_index] += 1
        next_state = {"counts": counts, "rewards": rewards, "last_arm": arm_index}
        return StrategyDecision(
            bid_value=max(0.0, float(true_value)) * self.arms[arm_index],
            state=next_state,
            diagnostics={
                "policy": "epsilon_greedy_shading",
                "mode": mode,
                "arm_index": arm_index,
                "shading": self.arms[arm_index],
            },
        )

    def observe(self, *, state, observation, context):
        output = dict(state)
        rewards = [float(value) for value in output.get("rewards", [0.0] * len(self.arms))]
        arm_index = output.get("last_arm")
        utility = observation.get("utility")
        if arm_index is not None and utility is not None:
            rewards[int(arm_index)] += float(utility)
        output["rewards"] = rewards
        return output


@register_strategy("strategy.budget_pacing")
class BudgetPacingStrategy(BaseBidStrategy):
    """Pace a hard buyer budget over the remaining rounds and products."""

    name = "strategy.budget_pacing"
    state_scope = "participant"

    def __init__(self, total_budget: float):
        self.total_budget = _nonnegative_finite(total_budget, "total_budget")

    def decide(self, *, true_value, state, observation, rng, context):
        spent = float(state.get("spent", 0.0))
        remaining = max(0.0, self.total_budget - spent)
        rounds_remaining = max(1, int(context.get("rounds_remaining", 1)))
        products = max(1, int(context.get("num_active_products", 1)))
        cap = remaining / (rounds_remaining * products)
        return StrategyDecision(
            bid_value=min(max(0.0, float(true_value)), cap),
            state={**state, "spent": spent},
            diagnostics={"policy": "budget_pacing", "remaining_budget": remaining, "bid_cap": cap},
        )

    def observe(self, *, state, observation, context):
        payment = observation.get("payment")
        spent = float(state.get("spent", 0.0))
        if payment is not None:
            spent += float(payment)
        return {**state, "spent": min(self.total_budget, spent)}
