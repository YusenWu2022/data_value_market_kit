from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from itertools import combinations

from dvmk.pricing.base import BaseMarketMechanism, PricingResult
from dvmk.pricing.registry import register_mechanism
from dvmk.pricing.utils import clean_money


@dataclass(frozen=True)
class PackageBid:
    bid_id: str
    buyer_id: str
    items: tuple[tuple[str, int], ...]
    amount: float
    true_value: float


def _subsets(items):
    for size in range(len(items) + 1):
        yield from combinations(items, size)


@register_mechanism("pricing.core_selecting_auction")
class CoreSelectingAuction(BaseMarketMechanism):
    """Exact small-market combinatorial auction with core-selecting payments.

    Winner determination enumerates feasible XOR package bids. Payments start at
    VCG and are minimally increased by water-filling until every enumerated
    bidder-coalition core constraint is satisfied.
    """

    name = "pricing.core_selecting_auction"

    def __init__(
        self,
        reserve_price: float = 0.0,
        max_package_bids: int = 22,
        max_buyers: int = 12,
        max_core_constraints: int = 4096,
        tolerance: float = 1e-8,
    ):
        self.reserve_price = float(reserve_price)
        self.max_package_bids = int(max_package_bids)
        self.max_buyers = int(max_buyers)
        self.max_core_constraints = int(max_core_constraints)
        self.tolerance = float(tolerance)

    @staticmethod
    def _items(raw):
        if isinstance(raw, dict):
            return tuple(sorted((str(key), max(1, int(value))) for key, value in raw.items()))
        return tuple(sorted((str(item), 1) for item in (raw or [])))

    def _package_bids(self, bids, market_context):
        rows = list(market_context.get("package_bids", []) or [])
        if rows:
            packages = []
            for index, row in enumerate(rows):
                amount = float(row.get("bid_value", row.get("amount", 0.0)))
                if amount < self.reserve_price:
                    continue
                packages.append(
                    PackageBid(
                        bid_id=str(row.get("bid_id", f"package_bid_{index}")),
                        buyer_id=str(row["buyer_id"]),
                        items=self._items(row.get("items", row.get("products"))),
                        amount=amount,
                        true_value=float(row.get("true_value", amount)),
                    )
                )
            if any(not bid.items for bid in packages):
                raise ValueError("Every package bid must contain at least one item")
            if len({bid.bid_id for bid in packages}) != len(packages):
                raise ValueError("Package bid_id values must be unique")
            return packages

        packages = []
        for index, bid in enumerate(bids):
            if float(bid.bid_value) < self.reserve_price:
                continue
            constraints = bid.constraints or {}
            items = constraints.get("items", constraints.get("products", [bid.product_id]))
            packages.append(
                PackageBid(
                    bid_id=str(constraints.get("bid_id", f"{bid.buyer_id}:{index}")),
                    buyer_id=bid.buyer_id,
                    items=self._items(items),
                    amount=float(bid.bid_value),
                    true_value=float(constraints.get("true_value", bid.bid_value)),
                )
            )
        if any(not bid.items for bid in packages):
            raise ValueError("Every package bid must contain at least one item")
        if len({bid.bid_id for bid in packages}) != len(packages):
            raise ValueError("Package bid_id values must be unique")
        return packages

    def _optimal(self, package_bids, supply, demand, allowed_buyers=None):
        if len(package_bids) > self.max_package_bids:
            raise ValueError(
                f"core_selecting_auction received {len(package_bids)} package bids; "
                f"max_package_bids={self.max_package_bids}"
            )
        best, best_value = (), 0.0
        for subset in _subsets(package_bids):
            item_use = defaultdict(int)
            buyer_use = defaultdict(int)
            feasible = True
            value = 0.0
            for bid in subset:
                if allowed_buyers is not None and bid.buyer_id not in allowed_buyers:
                    feasible = False
                    break
                buyer_use[bid.buyer_id] += 1
                buyer_limit = max(0, int(float(demand.get(bid.buyer_id, 1))))
                if buyer_use[bid.buyer_id] > buyer_limit:
                    feasible = False
                    break
                for item, quantity in bid.items:
                    item_use[item] += quantity
                    if item_use[item] > max(0, int(float(supply.get(item, 1)))):
                        feasible = False
                        break
                if not feasible:
                    break
                value += bid.amount
            ids = tuple(item.bid_id for item in subset)
            if feasible and (value > best_value + self.tolerance or (
                abs(value - best_value) <= self.tolerance and ids < tuple(x.bid_id for x in best)
            )):
                best, best_value = subset, value
        return list(best), best_value

    @staticmethod
    def _waterfill(payments, targets, caps, gap, tolerance):
        active = {buyer for buyer in targets if caps[buyer] - payments[buyer] > tolerance}
        while gap > tolerance and active:
            equal = gap / len(active)
            progressed = 0.0
            exhausted = set()
            for buyer in sorted(active):
                increase = min(equal, caps[buyer] - payments[buyer])
                payments[buyer] += increase
                progressed += increase
                if caps[buyer] - payments[buyer] <= tolerance:
                    exhausted.add(buyer)
            gap -= progressed
            active -= exhausted
            if progressed <= tolerance:
                break
        return gap

    def run(self, values, bids, supply, demand, market_context):
        package_bids = self._package_bids(bids, market_context)
        buyers = sorted({bid.buyer_id for bid in package_bids})
        if len(buyers) > self.max_buyers:
            raise ValueError(f"core constraints support at most max_buyers={self.max_buyers}")
        if 2 ** len(buyers) > self.max_core_constraints:
            raise ValueError(
                f"Would generate {2 ** len(buyers)} coalition constraints; "
                f"max_core_constraints={self.max_core_constraints}"
            )

        winners, reported_welfare = self._optimal(package_bids, supply, demand)
        winner_buyers = sorted({bid.buyer_id for bid in winners})
        winner_value = defaultdict(float)
        winner_true_value = defaultdict(float)
        for bid in winners:
            winner_value[bid.buyer_id] += bid.amount
            winner_true_value[bid.buyer_id] += bid.true_value

        vcg = {}
        all_buyers = set(buyers)
        for buyer in winner_buyers:
            _, without_welfare = self._optimal(
                package_bids, supply, demand, allowed_buyers=all_buyers - {buyer}
            )
            vcg[buyer] = max(0.0, without_welfare - (reported_welfare - winner_value[buyer]))

        payments = defaultdict(float, vcg)
        constraints = []
        for coalition_tuple in _subsets(buyers):
            coalition = set(coalition_tuple)
            coalition_winners, coalition_welfare = self._optimal(
                package_bids, supply, demand, allowed_buyers=coalition
            )
            targets = [buyer for buyer in winner_buyers if buyer not in coalition]
            right_hand_side = coalition_welfare - sum(
                winner_value[buyer] for buyer in winner_buyers if buyer in coalition
            )
            constraints.append((coalition_tuple, targets, max(0.0, right_hand_side)))

        binding = []
        for coalition, targets, lower_bound in sorted(
            constraints, key=lambda item: (-item[2], len(item[0]), item[0])
        ):
            deficit = lower_bound - sum(payments[buyer] for buyer in targets)
            if deficit <= self.tolerance:
                continue
            remainder = self._waterfill(
                payments, targets, winner_value, deficit, self.tolerance
            )
            binding.append(
                {
                    "coalition": list(coalition),
                    "payment_set": targets,
                    "lower_bound": clean_money(lower_bound),
                    "uplift": clean_money(deficit - max(0.0, remainder)),
                }
            )
            if remainder > self.tolerance:
                raise RuntimeError("Core payment constraints were infeasible under bidder IR caps")

        max_deficit = max(
            (
                lower_bound - sum(payments[buyer] for buyer in targets)
                for _, targets, lower_bound in constraints
            ),
            default=0.0,
        )
        allocation = defaultdict(list)
        seller_revenue = defaultdict(float)
        for bid in winners:
            allocation[bid.buyer_id].append(bid.bid_id)
            buyer_total = winner_value[bid.buyer_id]
            bid_payment = payments[bid.buyer_id] * bid.amount / max(buyer_total, self.tolerance)
            units = sum(quantity for _, quantity in bid.items)
            for item, quantity in bid.items:
                seller_revenue[item] += bid_payment * quantity / max(1, units)

        return PricingResult(
            mechanism=self.name,
            allocation=dict(allocation),
            payments={key: clean_money(value) for key, value in payments.items()},
            seller_revenue={key: clean_money(value) for key, value in seller_revenue.items()},
            welfare=clean_money(sum(winner_true_value.values())),
            diagnostics={
                "winning_package_bids": [bid.bid_id for bid in winners],
                "reported_welfare": clean_money(reported_welfare),
                "vcg_payments": {key: clean_money(value) for key, value in vcg.items()},
                "core_uplift": {
                    key: clean_money(payments[key] - vcg[key]) for key in winner_buyers
                },
                "num_core_constraints": len(constraints),
                "binding_constraint_preview": binding[:20],
                "maximum_core_deficit": clean_money(max(0.0, max_deficit)),
                "in_core": max_deficit <= self.tolerance,
                "individually_rational": all(
                    payments[buyer] <= winner_value[buyer] + self.tolerance
                    for buyer in winner_buyers
                ),
                "solver": "exact_subset_enumeration_plus_core_water_filling",
                "complexity": "O(2^package_bids * 2^buyers)",
                "payment_note": (
                    "Core-selecting payments generally sacrifice dominant-strategy truthfulness "
                    "to avoid VCG coalition deficits."
                ),
            },
        )
