"""Pipeline orchestrator — the 7-step engine that ties everything together."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from shelfgap.alerts.discord import DiscordAlert
from shelfgap.alerts.telegram import TelegramAlert
from shelfgap.collectors.walmart import WalmartCollector
from shelfgap.config import get_settings
from shelfgap.enrichers.amazon_enricher import AmazonEnricher
from shelfgap.enrichers.distributor_enricher import DistributorEnricher
from shelfgap.enrichers.ebay_enricher import EbayEnricher
from shelfgap.models.opportunity import Decision, Opportunity
from shelfgap.models.product import Product
from shelfgap.models.profit import ProfitInput
from shelfgap.scoring.decision import decide
from shelfgap.scoring.profit_calculator import calculate_profit
from shelfgap.scoring.scorer import ScoreInput, score_opportunity

logger = logging.getLogger(__name__)


@dataclass
class Pipeline:
    """The main ShelfGap pipeline.

    7 steps:
    1. Collect — Scan Walmart for candidates
    2. Filter — Apply seller count, price range, blacklists
    3. Enrich — Add Amazon (Keepa) + eBay data
    4. Match — Check distributor catalogs
    5. Score — 6-dimension weighted scoring
    6. Decide — HOT / WATCH / PASS routing
    7. Alert — Telegram + Discord notifications
    """

    walmart: WalmartCollector = field(default_factory=WalmartCollector)
    amazon_enricher: AmazonEnricher = field(default_factory=AmazonEnricher)
    ebay_enricher: EbayEnricher = field(default_factory=EbayEnricher)
    distributor_enricher: DistributorEnricher = field(default_factory=DistributorEnricher)
    telegram: TelegramAlert = field(default_factory=TelegramAlert)
    discord: DiscordAlert = field(default_factory=DiscordAlert)

    def run_clearance_scan(self, *, max_pages: int = 5) -> list[Opportunity]:
        """Scan Walmart clearance/rollback deals."""
        logger.info("=== Starting clearance scan ===")
        cfg = get_settings().scan

        # Step 1: Collect
        products: list[Product] = []
        for page in range(1, max_pages + 1):
            batch = self.walmart.get_deals(deal_type="clearance", page=page)
            if not batch:
                break
            products.extend(batch)
            logger.info("Collected page %d: %d products", page, len(batch))

        logger.info("Step 1 — Collected %d clearance products", len(products))

        return self._process_products(products)

    def run_category_scan(self, category_id: str, *, max_pages: int = 10) -> list[Opportunity]:
        """Scan a specific Walmart category for low-seller listings."""
        logger.info("=== Starting category scan: %s ===", category_id)

        products: list[Product] = []
        for page in range(1, max_pages + 1):
            batch = self.walmart.get_category_products(category_id, page=page)
            if not batch:
                break
            products.extend(batch)

        logger.info("Step 1 — Collected %d products from category", len(products))

        return self._process_products(products)

    def run_search_scan(self, query: str, *, max_pages: int = 5) -> list[Opportunity]:
        """Scan Walmart search results."""
        logger.info("=== Starting search scan: %s ===", query)

        products: list[Product] = []
        for page in range(1, max_pages + 1):
            batch = self.walmart.search_products(query, page=page)
            if not batch:
                break
            products.extend(batch)

        logger.info("Step 1 — Collected %d products from search", len(products))

        return self._process_products(products)

    def _process_products(self, products: list[Product]) -> list[Opportunity]:
        """Steps 2-7: Filter → Enrich → Match → Score → Decide → Alert."""
        cfg = get_settings().scan

        # Step 2: Filter
        filtered = []
        for p in products:
            if not p.upc and not p.walmart_id:
                continue
            if p.walmart_price is None:
                continue
            if p.walmart_price < cfg.min_price or p.walmart_price > cfg.max_price:
                continue
            if p.walmart_seller_count is not None and p.walmart_seller_count > cfg.max_sellers:
                continue
            if p.brand and p.brand.lower() in [b.lower() for b in cfg.brands_blacklist]:
                continue
            filtered.append(p)

        logger.info("Step 2 — %d products after filtering (from %d)", len(filtered), len(products))

        # Step 3: Enrich with Amazon + eBay data (skips if no UPC or no API keys)
        enriched_count = 0
        for p in filtered:
            if p.upc:
                try:
                    self.amazon_enricher.enrich(p)
                    enriched_count += 1
                except Exception:
                    logger.debug("Amazon enrichment failed for %s", p.upc, exc_info=True)
                try:
                    self.ebay_enricher.enrich(p)
                except Exception:
                    logger.debug("eBay enrichment failed for %s", p.upc, exc_info=True)

        logger.info("Step 3 — Enriched %d/%d products (rest have no UPC)", enriched_count, len(filtered))

        # Step 4: Match against distributor catalogs
        matches = []
        for p in filtered:
            product, dist = self.distributor_enricher.enrich(p)
            matches.append((product, dist))

        logger.info("Step 4 — Matched against distributor catalog")

        # Steps 5-7: Score, Decide, Alert
        opportunities = []
        for product, dist in matches:
            opp = self._score_and_decide(product, dist)
            if opp:
                opportunities.append(opp)

        # Sort by score descending
        opportunities.sort(key=lambda o: o.score_overall, reverse=True)

        # Step 7: Alert
        hot_deals = [o for o in opportunities if o.decision == Decision.HOT]
        for opp in hot_deals:
            self.telegram.send(opp)
            self.discord.send(opp)
            opp.alerted = True

        logger.info(
            "=== Scan complete: %d opportunities (%d HOT, %d WATCH, %d PASS) ===",
            len(opportunities),
            len([o for o in opportunities if o.decision == Decision.HOT]),
            len([o for o in opportunities if o.decision == Decision.WATCH]),
            len([o for o in opportunities if o.decision == Decision.PASS]),
        )

        return opportunities

    def _score_and_decide(self, product: Product, dist=None) -> Opportunity | None:
        """Score a single product and create an Opportunity."""
        # Determine best sell price and marketplace
        sell_price, sell_marketplace = self._best_sell_target(product)
        if sell_price is None or sell_price <= 0:
            return None

        buy_price = product.walmart_price
        if dist and dist.wholesale_price < buy_price:
            buy_price = dist.wholesale_price
            buy_marketplace = "distributor"
        else:
            buy_marketplace = "walmart"

        # Step 5: Profit calculation
        profit_input = ProfitInput(
            buy_price=buy_price,
            sell_price=sell_price,
            marketplace_fee_pct=0.15 if sell_marketplace in ("amazon", "walmart") else 0.12,
        )
        profit = calculate_profit(profit_input)

        if profit.margin_pct <= 0:
            return None

        # Step 6: Score
        score_input = ScoreInput(
            roi_pct=profit.roi_pct,
            margin_pct=profit.margin_pct,
            sold_count_30d=product.ebay_sold_count_30d or 0,
            active_listings=product.ebay_active_listings or 0,
            seller_count=product.walmart_seller_count or 1,
            bsr=product.amazon_bsr,
            oos_events_30d=0,  # TODO: calculate from price_history
            in_distributor_catalog=dist is not None,
        )
        score = score_opportunity(score_input)

        # Step 6b: Decision
        decision, opp_type = decide(
            score,
            is_clearance=product.is_clearance,
            in_distributor_catalog=dist is not None,
            margin_pct=profit.margin_pct,
            seller_count=product.walmart_seller_count or 1,
            oos_events=0,
        )

        return Opportunity(
            upc=product.upc or product.walmart_id or "",
            opportunity_type=opp_type,
            decision=decision,
            score_overall=score.overall,
            score_profit=score.profit,
            score_sell_through=score.sell_through,
            score_competition=score.competition,
            score_demand=score.demand,
            score_stock_instability=score.stock_instability,
            score_supply_available=score.supply_available,
            buy_price=buy_price,
            sell_price=sell_price,
            net_profit=profit.net_profit,
            roi_pct=profit.roi_pct,
            margin_pct=profit.margin_pct,
            buy_marketplace=buy_marketplace,
            sell_marketplace=sell_marketplace,
            seller_count=product.walmart_seller_count or 1,
            title=product.title,
            brand=product.brand,
            category=product.category,
            product_url=f"https://www.walmart.com/ip/{product.walmart_id}" if product.walmart_id else "",
            distributor_name=dist.distributor_name if dist else None,
        )

    @staticmethod
    def _best_sell_target(product: Product) -> tuple[float | None, str]:
        """Pick the highest sell price across Amazon and eBay.

        Falls back to Walmart was_price as a rough market value estimate
        when no cross-marketplace data is available.
        """
        candidates: list[tuple[float, str]] = []

        if product.amazon_price and product.amazon_price > 0:
            candidates.append((product.amazon_price, "amazon"))
        if product.ebay_median_sold_price and product.ebay_median_sold_price > 0:
            candidates.append((product.ebay_median_sold_price, "ebay"))

        # Fallback: use Walmart's was_price as a market value proxy
        if not candidates and product.walmart_was_price and product.walmart_was_price > 0:
            candidates.append((product.walmart_was_price, "walmart_msrp"))

        if not candidates:
            return None, ""

        candidates.sort(key=lambda x: x[0], reverse=True)
        return candidates[0]

    def close(self) -> None:
        self.walmart.close()
        self.amazon_enricher.close()
        self.ebay_enricher.close()
        self.telegram.close()
        self.discord.close()
