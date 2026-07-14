from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from dvmk.pricing.base import BaseMarketMechanism, PricingResult
from dvmk.pricing.registry import register_mechanism
from dvmk.pricing.utils import clean_money, group_by_product, value_of


@dataclass
class AskUnit:
    seller_id: str
    product_id: str
    ask_price: float


@register_mechanism("pricing.mcafee_double_auction")
class McAfeeDoubleAuction(BaseMarketMechanism):
    """McAfee-style double auction for buyer bids and seller asks."""

    name = "pricing.mcafee_double_auction"

    @staticmethod
    def _expand_asks(market_context) -> dict[str, list[AskUnit]]:
        raw = market_context.get("asks", {}) or {}
        by_product = defaultdict(list)

        for product_id, entries in raw.items():
            for entry in entries:
                quantity = max(1, int(float(entry.get("quantity", 1))))
                for _ in range(quantity):
                    by_product[product_id].append(
                        AskUnit(
                            seller_id=str(entry["seller_id"]),
                            product_id=product_id,
                            ask_price=float(entry["ask_price"]),
                        )
                    )

        return dict(by_product)

    def run(self, values, bids, supply, demand, market_context):
        asks_by_product = self._expand_asks(market_context)
        bids_by_product = group_by_product(bids)

        allocation = defaultdict(list)
        payments = defaultdict(float)
        seller_revenue = defaultdict(float)
        seller_payments = defaultdict(float)
        diagnostics_by_product = {}
        winning_bids = []

        for product_id, product_bids in bids_by_product.items():
            buyers = sorted(product_bids, key=lambda b: (-float(b.bid_value), b.buyer_id))
            sellers = sorted(asks_by_product.get(product_id, []), key=lambda a: (a.ask_price, a.seller_id))
            max_pairs = min(len(buyers), len(sellers))

            k = 0
            for idx in range(max_pairs):
                if float(buyers[idx].bid_value) >= float(sellers[idx].ask_price):
                    k = idx + 1
                else:
                    break

            if k == 0:
                diagnostics_by_product[product_id] = {"breakeven_index": 0, "trades": 0}
                continue

            use_midpoint = False
            trade_count = 0
            buyer_price = 0.0
            seller_price = 0.0

            if k < max_pairs:
                midpoint = (float(buyers[k].bid_value) + float(sellers[k].ask_price)) / 2.0
                if float(buyers[k - 1].bid_value) >= midpoint >= float(sellers[k - 1].ask_price):
                    use_midpoint = True
                    trade_count = k
                    buyer_price = midpoint
                    seller_price = midpoint

            if not use_midpoint:
                trade_count = k - 1
                if trade_count <= 0:
                    diagnostics_by_product[product_id] = {
                        "breakeven_index": k,
                        "trades": 0,
                        "rule": "trade_reduction_no_trade",
                    }
                    continue

                buyer_price = float(buyers[k - 1].bid_value)
                seller_price = float(sellers[k - 1].ask_price)

            for idx in range(trade_count):
                bid = buyers[idx]
                ask = sellers[idx]

                allocation[bid.buyer_id].append(product_id)
                payments[bid.buyer_id] += buyer_price
                seller_payments[ask.seller_id] += seller_price
                seller_revenue[product_id] += buyer_price
                winning_bids.append(bid)

            diagnostics_by_product[product_id] = {
                "breakeven_index": k,
                "trades": trade_count,
                "rule": "midpoint" if use_midpoint else "trade_reduction",
                "buyer_price": clean_money(buyer_price),
                "seller_price": clean_money(seller_price),
                "platform_surplus": clean_money((buyer_price - seller_price) * trade_count),
            }

        welfare = sum(value_of(values, b.buyer_id, b.product_id, b.bid_value) for b in winning_bids)
        total_buyer_payments = sum(payments.values())
        total_seller_payments = sum(seller_payments.values())

        return PricingResult(
            mechanism=self.name,
            allocation=dict(allocation),
            payments={k: clean_money(v) for k, v in payments.items()},
            seller_revenue={k: clean_money(v) for k, v in seller_revenue.items()},
            welfare=clean_money(welfare),
            diagnostics={
                "products": diagnostics_by_product,
                "seller_payments": {k: clean_money(v) for k, v in seller_payments.items()},
                "platform_surplus": clean_money(total_buyer_payments - total_seller_payments),
                "weak_budget_balance": total_buyer_payments + 1e-9 >= total_seller_payments,
            },
        )