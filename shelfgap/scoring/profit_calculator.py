"""Pure profit calculation — no I/O, no side effects."""

from __future__ import annotations

from shelfgap.models.profit import ProfitInput, ProfitResult


def calculate_profit(inp: ProfitInput) -> ProfitResult:
    """Calculate net profit, ROI, and margin for an arbitrage opportunity."""

    # Buy side costs
    cashback_amount = inp.buy_price * (inp.cashback_pct / 100)
    effective_buy = inp.buy_price - inp.coupon_discount - cashback_amount
    sales_tax = effective_buy * (inp.sales_tax_pct / 100)
    total_cost = effective_buy + sales_tax + inp.shipping_to_you + inp.prep_cost

    # Sell side fees
    marketplace_fee = inp.sell_price * inp.marketplace_fee_pct
    total_fees = marketplace_fee + inp.fulfillment_fee + inp.shipping_to_warehouse

    # Risk adjustments
    return_risk_cost = inp.sell_price * inp.return_risk_pct
    total_deductions = total_cost + total_fees + return_risk_cost + inp.storage_cost + inp.misc_buffer

    net_profit = inp.sell_price - total_deductions
    roi_pct = (net_profit / total_cost * 100) if total_cost > 0 else 0.0
    margin_pct = (net_profit / inp.sell_price * 100) if inp.sell_price > 0 else 0.0

    return ProfitResult(
        total_cost=round(total_cost, 2),
        total_fees=round(total_fees, 2),
        cashback_amount=round(cashback_amount, 2),
        sales_tax=round(sales_tax, 2),
        return_risk_cost=round(return_risk_cost, 2),
        net_profit=round(net_profit, 2),
        roi_pct=round(roi_pct, 2),
        margin_pct=round(margin_pct, 2),
    )
