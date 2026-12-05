"""Tests for the profit calculator — the most critical math in the system."""

from shelfgap.models.profit import ProfitInput
from shelfgap.scoring.profit_calculator import calculate_profit


def test_basic_profit():
    """Simple buy-low sell-high scenario."""
    result = calculate_profit(ProfitInput(
        buy_price=10.00,
        sell_price=25.00,
        marketplace_fee_pct=0.15,
    ))
    assert result.net_profit > 0
    assert result.roi_pct > 0
    assert result.margin_pct > 0


def test_negative_profit():
    """Selling below cost should yield negative profit."""
    result = calculate_profit(ProfitInput(
        buy_price=25.00,
        sell_price=20.00,
        marketplace_fee_pct=0.15,
    ))
    assert result.net_profit < 0
    assert result.roi_pct < 0


def test_cashback_reduces_cost():
    """Cashback should reduce total cost and increase profit."""
    without_cashback = calculate_profit(ProfitInput(
        buy_price=20.00,
        sell_price=40.00,
        marketplace_fee_pct=0.15,
    ))
    with_cashback = calculate_profit(ProfitInput(
        buy_price=20.00,
        sell_price=40.00,
        marketplace_fee_pct=0.15,
        cashback_pct=5.0,
    ))
    assert with_cashback.net_profit > without_cashback.net_profit
    assert with_cashback.cashback_amount == 1.00


def test_all_fees_included():
    """Every fee type should reduce profit."""
    minimal = calculate_profit(ProfitInput(
        buy_price=10.00,
        sell_price=30.00,
    ))
    loaded = calculate_profit(ProfitInput(
        buy_price=10.00,
        sell_price=30.00,
        shipping_to_you=2.00,
        sales_tax_pct=8.0,
        prep_cost=1.50,
        fulfillment_fee=5.00,
        shipping_to_warehouse=3.00,
        return_risk_pct=0.05,
        storage_cost=0.50,
        misc_buffer=1.00,
    ))
    assert loaded.net_profit < minimal.net_profit
    assert loaded.total_cost > minimal.total_cost
    assert loaded.total_fees > minimal.total_fees


def test_walmart_to_amazon_realistic():
    """Realistic Walmart clearance → Amazon FBA scenario."""
    result = calculate_profit(ProfitInput(
        buy_price=12.97,          # Walmart clearance price
        sell_price=29.99,          # Amazon listing price
        marketplace_fee_pct=0.15,  # Amazon referral fee
        fulfillment_fee=5.50,      # FBA pick & pack
        shipping_to_warehouse=0.80,  # Ship to FBA warehouse
        sales_tax_pct=8.25,        # Sales tax on purchase
        prep_cost=1.00,            # Poly bag + label
        return_risk_pct=0.03,
    ))
    # Should be profitable
    assert result.net_profit > 0
    assert result.roi_pct > 20  # At least 20% ROI
