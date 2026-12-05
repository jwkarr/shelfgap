"""Profit calculation models — adapted from JohnnyQN pattern."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, kw_only=True)
class ProfitInput:
    """All inputs needed to calculate profit on an arbitrage opportunity."""

    # Buy side
    buy_price: float
    shipping_to_you: float = 0.0
    sales_tax_pct: float = 0.0
    prep_cost: float = 0.0
    cashback_pct: float = 0.0
    coupon_discount: float = 0.0

    # Sell side
    sell_price: float
    marketplace_fee_pct: float = 0.15  # Amazon 15%, Walmart 15%, eBay 12-13%
    fulfillment_fee: float = 0.0       # FBA fee, WFS fee, etc.
    shipping_to_warehouse: float = 0.0

    # Risk adjustments
    return_risk_pct: float = 0.03  # % of sell price
    storage_cost: float = 0.0
    misc_buffer: float = 0.0


@dataclass(frozen=True, kw_only=True)
class ProfitResult:
    """Output of the profit calculator."""

    total_cost: float
    total_fees: float
    cashback_amount: float
    sales_tax: float
    return_risk_cost: float
    net_profit: float
    roi_pct: float
    margin_pct: float
