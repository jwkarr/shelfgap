"""Decision engine — routes scored opportunities to HOT / WATCH / PASS."""

from __future__ import annotations

from shelfgap.config import get_settings
from shelfgap.models.opportunity import Decision, OpportunityType
from shelfgap.scoring.scorer import ScoreResult


def decide(
    score: ScoreResult,
    *,
    is_clearance: bool = False,
    in_distributor_catalog: bool = False,
    margin_pct: float = 0.0,
    seller_count: int = 0,
    oos_events: int = 0,
) -> tuple[Decision, OpportunityType]:
    """Determine decision and classify the opportunity type."""
    cfg = get_settings().scoring

    # Classify opportunity type
    opp_type = _classify(
        is_clearance=is_clearance,
        in_distributor_catalog=in_distributor_catalog,
        margin_pct=margin_pct,
        seller_count=seller_count,
        oos_events=oos_events,
    )

    # Screaming deals always get HOT
    if opp_type == OpportunityType.SCREAMING_DEAL:
        return Decision.HOT, opp_type

    # Score-based decision
    if score.overall >= cfg.hot_deal_threshold:
        return Decision.HOT, opp_type
    if score.overall >= cfg.watch_threshold:
        return Decision.WATCH, opp_type
    return Decision.PASS, opp_type


def _classify(
    *,
    is_clearance: bool,
    in_distributor_catalog: bool,
    margin_pct: float,
    seller_count: int,
    oos_events: int,
) -> OpportunityType:
    """Classify into one of the four opportunity types."""
    # Screaming deal: clearance + huge margin
    if is_clearance and margin_pct >= 50:
        return OpportunityType.SCREAMING_DEAL

    # Wholesale opportunity: found in distributor catalog
    if in_distributor_catalog:
        return OpportunityType.WHOLESALE_OPP

    # Supply gap: low sellers + frequent OOS
    if seller_count <= 3 and oos_events >= 2:
        return OpportunityType.SUPPLY_GAP

    # Default: clearance flip
    return OpportunityType.CLEARANCE_FLIP
