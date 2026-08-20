from __future__ import annotations

import math
from collections import defaultdict

from dvmk.pricing.base import BaseMarketMechanism, PricingResult
from dvmk.pricing.registry import register_mechanism
from dvmk.pricing.utils import capacity_of, clean_money, demand_of, value_of


def _identity(size, diagonal=1.0):
    return [[diagonal if row == column else 0.0 for column in range(size)] for row in range(size)]


def _inverse(matrix):
    size = len(matrix)
    augmented = [list(row) + identity for row, identity in zip(matrix, _identity(size))]
    for column in range(size):
        pivot = max(range(column, size), key=lambda row: abs(augmented[row][column]))
        if abs(augmented[pivot][column]) < 1e-12:
            raise ValueError("Bandit covariance matrix is singular; increase ridge")
        augmented[column], augmented[pivot] = augmented[pivot], augmented[column]
        divisor = augmented[column][column]
        augmented[column] = [value / divisor for value in augmented[column]]
        for row in range(size):
            if row == column:
                continue
            factor = augmented[row][column]
            augmented[row] = [
                value - factor * base
                for value, base in zip(augmented[row], augmented[column])
            ]
    return [row[size:] for row in augmented]


def _matvec(matrix, vector):
    return [sum(value * item for value, item in zip(row, vector)) for row in matrix]


def _dot(left, right):
    return sum(x * y for x, y in zip(left, right))


@register_mechanism("pricing.contextual_bandit_posted_price")
class ContextualBanditPostedPrice(BaseMarketMechanism):
    """Stateful disjoint-LinUCB dynamic posted pricing with finite price arms."""

    name = "pricing.contextual_bandit_posted_price"

    def __init__(
        self,
        price_grid: list[float] | dict[str, list[float]],
        context_features: list[str] | None = None,
        alpha: float = 1.0,
        ridge: float = 1.0,
        min_trials_per_arm: int = 1,
    ):
        self.price_grid = price_grid
        self.context_features = [str(name) for name in (context_features or [])]
        self.alpha = float(alpha)
        self.ridge = float(ridge)
        self.min_trials_per_arm = max(0, int(min_trials_per_arm))

    def _prices(self, product_id):
        raw = self.price_grid.get(product_id, self.price_grid.get("default", [])) if isinstance(
            self.price_grid, dict
        ) else self.price_grid
        prices = sorted({float(value) for value in raw if float(value) >= 0})
        if not prices:
            raise ValueError(f"No non-negative price_grid arms configured for {product_id}")
        return prices

    def _context(self, bid, market_context):
        constraints = bid.constraints or {}
        raw = constraints.get("context", {}) or {}
        buyer_context = (market_context.get("buyer_context", {}) or {}).get(bid.buyer_id, {}) or {}
        product_context = (market_context.get("product_context", {}) or {}).get(bid.product_id, {}) or {}
        merged = {**product_context, **buyer_context, **raw}
        if self.context_features:
            return [1.0] + [float(merged.get(name, 0.0)) for name in self.context_features]
        vector = constraints.get("context_features", merged.get("features", []))
        if isinstance(vector, dict):
            vector = [vector[key] for key in sorted(vector)]
        return [1.0] + [float(value) for value in (vector or [])]

    def _state_key(self, product_id, price):
        return f"{product_id}::{price:.12g}"

    def _new_arm(self, dimension):
        return {"A": _identity(dimension, self.ridge), "b": [0.0] * dimension, "trials": 0}

    def _load_state(self, market_context, product_ids, dimension):
        saved = market_context.get("bandit_state", {}) or {}
        state = {
            str(key): {
                "A": [[float(value) for value in row] for row in arm["A"]],
                "b": [float(value) for value in arm["b"]],
                "trials": int(arm.get("trials", 0)),
            }
            for key, arm in saved.items()
        }
        for product_id in product_ids:
            for price in self._prices(product_id):
                key = self._state_key(product_id, price)
                arm = saved.get(key)
                if arm is None:
                    state[key] = self._new_arm(dimension)
                    continue
                if len(arm.get("b", [])) != dimension or len(arm.get("A", [])) != dimension:
                    raise ValueError(f"bandit_state dimension mismatch for arm {key}")
                state[key] = {
                    "A": [[float(value) for value in row] for row in arm["A"]],
                    "b": [float(value) for value in arm["b"]],
                    "trials": int(arm.get("trials", 0)),
                }
        return state

    @staticmethod
    def _update(arm, context, accepted):
        for row in range(len(context)):
            for column in range(len(context)):
                arm["A"][row][column] += context[row] * context[column]
            arm["b"][row] += float(accepted) * context[row]
        arm["trials"] += 1

    def _choose(self, product_id, prices, context, state):
        under_sampled = [
            price
            for price in prices
            if state[self._state_key(product_id, price)]["trials"] < self.min_trials_per_arm
        ]
        if under_sampled:
            return under_sampled[0], {"mode": "forced_exploration", "scores": {}}

        scores = {}
        for price in prices:
            arm = state[self._state_key(product_id, price)]
            inverse = _inverse(arm["A"])
            theta = _matvec(inverse, arm["b"])
            mean = _dot(theta, context)
            uncertainty = math.sqrt(max(0.0, _dot(context, _matvec(inverse, context))))
            optimistic_conversion = max(0.0, min(1.0, mean + self.alpha * uncertainty))
            scores[price] = price * optimistic_conversion
        selected = max(prices, key=lambda price: (scores[price], -price))
        return selected, {
            "mode": "linucb",
            "scores": {str(price): clean_money(score) for price, score in scores.items()},
        }

    def run(self, values, bids, supply, demand, market_context):
        ordered = list(bids)
        if not ordered:
            return PricingResult(self.name, {}, {}, {}, 0.0, {"bandit_state": {}, "rounds": []})
        contexts = [self._context(bid, market_context) for bid in ordered]
        dimension = len(contexts[0])
        if any(len(context) != dimension for context in contexts):
            raise ValueError("All contextual-bandit feature vectors must have equal length")
        products = sorted({bid.product_id for bid in ordered})
        state = self._load_state(market_context, products, dimension)
        allocation = defaultdict(list)
        payments = defaultdict(float)
        seller_revenue = defaultdict(float)
        product_used = defaultdict(int)
        buyer_used = defaultdict(int)
        accepted_bids = []
        trace = []

        for round_index, (bid, context) in enumerate(zip(ordered, contexts), start=1):
            if product_used[bid.product_id] >= capacity_of(supply, bid.product_id, 1):
                trace.append({"round": round_index, "buyer_id": bid.buyer_id, "skipped": "supply"})
                continue
            if buyer_used[bid.buyer_id] >= demand_of(demand, bid.buyer_id, 10**9):
                trace.append({"round": round_index, "buyer_id": bid.buyer_id, "skipped": "demand"})
                continue
            prices = self._prices(bid.product_id)
            price, decision = self._choose(bid.product_id, prices, context, state)
            accepted = float(bid.bid_value) + 1e-9 >= price
            self._update(state[self._state_key(bid.product_id, price)], context, accepted)
            if accepted:
                allocation[bid.buyer_id].append(bid.product_id)
                payments[bid.buyer_id] += price
                seller_revenue[bid.product_id] += price
                product_used[bid.product_id] += 1
                buyer_used[bid.buyer_id] += 1
                accepted_bids.append(bid)
            trace.append(
                {
                    "round": round_index,
                    "buyer_id": bid.buyer_id,
                    "product_id": bid.product_id,
                    "price": clean_money(price),
                    "accepted": accepted,
                    "context": context,
                    **decision,
                }
            )

        welfare = sum(
            value_of(values, bid.buyer_id, bid.product_id, bid.bid_value)
            for bid in accepted_bids
        )
        serializable_state = {
            key: {
                "A": [[clean_money(value, 10) for value in row] for row in arm["A"]],
                "b": [clean_money(value, 10) for value in arm["b"]],
                "trials": arm["trials"],
            }
            for key, arm in state.items()
        }
        return PricingResult(
            mechanism=self.name,
            allocation=dict(allocation),
            payments={key: clean_money(value) for key, value in payments.items()},
            seller_revenue={key: clean_money(value) for key, value in seller_revenue.items()},
            welfare=clean_money(welfare),
            diagnostics={
                "rounds": trace,
                "bandit_state": serializable_state,
                "num_accepted": len(accepted_bids),
                "alpha": self.alpha,
                "ridge": self.ridge,
                "policy": "disjoint_linucb_revenue_upper_confidence_bound",
                "state_reuse": "Pass diagnostics.bandit_state as market_context.bandit_state",
                "incentive_note": (
                    "Posted offers are non-personalized conditional on declared context; "
                    "context manipulation is outside the incentive model."
                ),
            },
        )
