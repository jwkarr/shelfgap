"""6-dimension weighted opportunity scorer — adapted from MarketDelta pattern."""

from __future__ import annotations

from dataclasses import dataclass

from shelfgap.config import get_settings


@dataclass(frozen=True)
class ScoreInput:
    """Raw metrics fed into the scorer."""

    # Profit
    roi_pct: float
    margin_pct: float

    # Sell-through (eBay: sold / active)
    sold_count_30d: int = 0
    active_listings: int = 0

    # Competition (Walmart seller count)
    seller_count: int = 1

    # Demand (Amazon BSR — lower = better)
    bsr: int | None = None

    # Stock instability (count of OOS events in last 30 days)
    oos_events_30d: int = 0

    # Supply (is it in a distributor catalog?)
    in_distributor_catalog: bool = False


@dataclass(frozen=True)
class ScoreResult:
    """Scores for each dimension plus overall."""

    profit: float
    sell_through: float
    competition: float
    demand: float
    stock_instability: float
    supply_available: float
    overall: float


def score_opportunity(inp: ScoreInput) -> ScoreResult:
    """Score an opportunity across 6 dimensions (0-100 each)."""
    cfg = get_settings().scoring

    profit = _score_profit(inp.roi_pct, inp.margin_pct)
    sell_through = _score_sell_through(inp.sold_count_30d, inp.active_listings)
    competition = _score_competition(inp.seller_count)
    demand = _score_demand(inp.bsr)
    stock_instability = _score_stock_instability(inp.oos_events_30d)
    supply_available = _score_supply(inp.in_distributor_catalog)

    # Hard kill: zero profit = zero overall
    if profit == 0:
        overall = 0.0
    else:
        overall = (
            profit * cfg.w_profit
            + sell_through * cfg.w_sell_through
            + competition * cfg.w_competition
            + demand * cfg.w_demand
            + stock_instability * cfg.w_stock_instability
            + supply_available * cfg.w_supply_available
        )

    return ScoreResult(
        profit=round(profit, 1),
        sell_through=round(sell_through, 1),
        competition=round(competition, 1),
        demand=round(demand, 1),
        stock_instability=round(stock_instability, 1),
        supply_available=round(supply_available, 1),
        overall=round(overall, 1),
    )


def _score_profit(roi_pct: float, margin_pct: float) -> float:
    """Higher ROI and margin = higher score. Target: 30% ROI, 15% margin."""
    if roi_pct <= 0 or margin_pct <= 0:
        return 0.0
    roi_score = min(100, (roi_pct / 30) * 100)
    margin_score = min(100, (margin_pct / 15) * 100)
    return roi_score * 0.6 + margin_score * 0.4


def _score_sell_through(sold_30d: int, active: int) -> float:
    """Higher sell-through rate = more liquid market."""
    if active == 0:
        return 50.0  # No data — neutral
    str_pct = (sold_30d / active) * 100
    return min(100, str_pct)


def _score_competition(seller_count: int) -> float:
    """Fewer sellers = less competition = higher score."""
    if seller_count <= 1:
        return 100.0
    if seller_count == 2:
        return 85.0
    if seller_count == 3:
        return 70.0
    if seller_count <= 5:
        return 50.0
    if seller_count <= 10:
        return 30.0
    return max(0, 100 - seller_count * 5)


def _score_demand(bsr: int | None) -> float:
    """Lower BSR = higher demand = higher score."""
    if bsr is None:
        return 50.0  # No data — neutral
    if bsr <= 1000:
        return 100.0
    if bsr <= 5000:
        return 90.0
    if bsr <= 20000:
        return 75.0
    if bsr <= 50000:
        return 60.0
    if bsr <= 100000:
        return 40.0
    if bsr <= 200000:
        return 20.0
    return 10.0


def _score_stock_instability(oos_events: int) -> float:
    """More OOS events = more supply gaps = higher opportunity score."""
    if oos_events == 0:
        return 20.0  # Always in stock — less opportunity
    if oos_events == 1:
        return 50.0
    if oos_events <= 3:
        return 75.0
    return 100.0  # Frequently OOS — high opportunity


def _score_supply(in_catalog: bool) -> float:
    """Available from a distributor = wholesale opportunity."""
    return 100.0 if in_catalog else 0.0
