"""Scored opportunity model — the output of the pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


class OpportunityType(str, Enum):
    CLEARANCE_FLIP = "clearance_flip"      # Lane 1: clearance + huge margin
    SUPPLY_GAP = "supply_gap"              # Both: low sellers + OOS gaps
    WHOLESALE_OPP = "wholesale_opp"        # Lane 2: found in distributor catalog
    SCREAMING_DEAL = "screaming_deal"      # Exception: >50% margin, go buy now


class Decision(str, Enum):
    HOT = "hot"      # Score >= 75 — immediate alert
    WATCH = "watch"  # Score >= 55 — daily digest
    PASS = "pass"    # Score < 55 — log only


@dataclass(kw_only=True)
class Opportunity:
    """A scored arbitrage opportunity."""

    id: int | None = None
    upc: str
    opportunity_type: OpportunityType
    decision: Decision

    # Scores (0-100 each)
    score_overall: float
    score_profit: float
    score_sell_through: float
    score_competition: float
    score_demand: float
    score_stock_instability: float
    score_supply_available: float

    # Profit summary
    buy_price: float
    sell_price: float
    net_profit: float
    roi_pct: float
    margin_pct: float

    # Context
    buy_marketplace: str   # "walmart", "distributor"
    sell_marketplace: str  # "amazon", "ebay", "walmart"
    seller_count: int
    title: str
    brand: str
    category: str
    product_url: str = ""
    distributor_name: str | None = None

    # Metadata
    detected_at: datetime = field(default_factory=datetime.utcnow)
    alerted: bool = False
    notes: str = ""
