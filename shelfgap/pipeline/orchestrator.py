"""Pipeline orchestrator — the 7-step engine that ties everything together."""

from __future__ import annotations

import csv
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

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

    Steps:
    1. Collect — Scan Walmart for candidates
    2. Deduplicate — Remove duplicate walmart_ids
    3. Filter — Apply seller count, price range, blacklists
    4. Detail enrich — Fetch full product details (UPC, offers) if proxy available
    5. Cross-marketplace enrich — Add Amazon (Keepa) + eBay data
    6. Match — Check distributor catalogs
    7. Score — 6-dimension weighted scoring + decide + alert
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

        products: list[Product] = []
        for page in range(1, max_pages + 1):
            batch = self.walmart.get_deals(deal_type="clearance", page=page)
            if not batch:
                break
            products.extend(batch)
            logger.info("Collected page %d: %d products", page, len(batch))

        logger.info("Step 1 -- Collected %d clearance products", len(products))
        return self._process_products(products)

    def run_rollback_scan(self, *, max_pages: int = 5) -> list[Opportunity]:
        """Scan Walmart rollback deals."""
        logger.info("=== Starting rollback scan ===")

        products: list[Product] = []
        for page in range(1, max_pages + 1):
            batch = self.walmart.get_deals(deal_type="rollback", page=page)
            if not batch:
                break
            products.extend(batch)
            logger.info("Collected page %d: %d products", page, len(batch))

        logger.info("Step 1 -- Collected %d rollback products", len(products))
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

        logger.info("Step 1 -- Collected %d products from category", len(products))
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

        logger.info("Step 1 -- Collected %d products from search", len(products))
        return self._process_products(products)

    def _process_products(self, products: list[Product]) -> list[Opportunity]:
        """Steps 2-7: Dedup -> Filter -> Detail -> Enrich -> Match -> Score -> Alert."""
        cfg = get_settings().scan

        # Step 2: Deduplicate by walmart_id
        seen_ids: set[str] = set()
        deduped: list[Product] = []
        for p in products:
            key = p.walmart_id or p.upc or id(p)
            if key in seen_ids:
                continue
            seen_ids.add(key)
            deduped.append(p)

        logger.info("Step 2 -- %d unique products (removed %d dupes)", len(deduped), len(products) - len(deduped))

        # Step 3: Filter
        filtered = []
        for p in deduped:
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

        logger.info("Step 3 -- %d products after filtering", len(filtered))

        # Step 4: Fetch full product details (UPC, all offers, stock notes)
        # This uses the /products/details endpoint which needs a proxy for scale.
        # Bail out early if the first N attempts all fail (no proxy configured).
        detail_count = 0
        consecutive_failures = 0
        max_consecutive_failures = 3  # Give up after 3 failures in a row

        for p in filtered:
            if consecutive_failures >= max_consecutive_failures:
                break  # Likely blocked — no point hammering
            if p.upc:
                continue  # Already have UPC, skip detail fetch
            if not p.walmart_id:
                continue
            try:
                detailed = self.walmart.get_product(p.walmart_id)
                if detailed and detailed.upc:
                    p.upc = detailed.upc
                    if detailed.walmart_seller_count is not None:
                        p.walmart_seller_count = detailed.walmart_seller_count
                    if detailed.walmart_stock_note:
                        p.walmart_stock_note = detailed.walmart_stock_note
                    if detailed.brand:
                        p.brand = detailed.brand
                    if detailed.category:
                        p.category = detailed.category
                    if detailed.category_path:
                        p.category_path = detailed.category_path
                    detail_count += 1
                    consecutive_failures = 0
                else:
                    consecutive_failures += 1
            except Exception:
                consecutive_failures += 1
                logger.debug("Detail fetch failed for %s", p.walmart_id, exc_info=True)

        if consecutive_failures >= max_consecutive_failures and detail_count == 0:
            logger.info("Step 4 -- Detail endpoint blocked (need proxy). Continuing without UPCs.")
        elif detail_count > 0:
            logger.info("Step 4 -- Enriched %d products with full details (UPC, offers)", detail_count)
        else:
            logger.info("Step 4 -- No products needed detail fetch")

        # Re-filter after detail enrichment (some may now have seller_count > max)
        if detail_count > 0:
            filtered = [
                p for p in filtered
                if p.walmart_seller_count is None or p.walmart_seller_count <= cfg.max_sellers
            ]

        # Step 5: Enrich with Amazon + eBay data (skips if no UPC or no API keys)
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

        logger.info("Step 5 -- Cross-marketplace enriched %d/%d products", enriched_count, len(filtered))

        # Step 6: Match against distributor catalogs
        matches = []
        for p in filtered:
            product, dist = self.distributor_enricher.enrich(p)
            matches.append((product, dist))

        logger.info("Step 6 -- Matched against distributor catalog")

        # Step 7: Score, Decide, Alert
        opportunities = []
        for product, dist in matches:
            opp = self._score_and_decide(product, dist)
            if opp:
                opportunities.append(opp)

        # Sort by score descending
        opportunities.sort(key=lambda o: o.score_overall, reverse=True)

        # Alert HOT deals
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
        sell_price, sell_marketplace = self._best_sell_target(product)
        if sell_price is None or sell_price <= 0:
            return None

        buy_price = product.walmart_price
        if dist and dist.wholesale_price < buy_price:
            buy_price = dist.wholesale_price
            buy_marketplace = "distributor"
        else:
            buy_marketplace = "walmart"

        profit_input = ProfitInput(
            buy_price=buy_price,
            sell_price=sell_price,
            marketplace_fee_pct=0.15 if sell_marketplace in ("amazon", "walmart", "walmart_msrp") else 0.12,
        )
        profit = calculate_profit(profit_input)

        if profit.margin_pct <= 0:
            return None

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
            brand=product.brand or "",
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


# --- CSV Export ---

CSV_COLUMNS = [
    "decision", "score_overall", "opportunity_type", "title", "brand", "category",
    "buy_price", "sell_price", "net_profit", "roi_pct", "margin_pct",
    "buy_marketplace", "sell_marketplace", "seller_count", "upc",
    "score_profit", "score_sell_through", "score_competition",
    "score_demand", "score_stock_instability", "score_supply_available",
    "product_url", "distributor_name", "detected_at",
]


def export_csv(opportunities: list[Opportunity], output_path: str | Path | None = None) -> Path:
    """Export opportunities to CSV. Returns the path written."""
    if output_path is None:
        os.makedirs("data/exports", exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = Path(f"data/exports/scan_{timestamp}.csv")
    else:
        output_path = Path(output_path)

    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for opp in opportunities:
            row = {col: getattr(opp, col, "") for col in CSV_COLUMNS}
            row["decision"] = opp.decision.value
            row["opportunity_type"] = opp.opportunity_type.value
            row["detected_at"] = opp.detected_at.isoformat() if opp.detected_at else ""
            writer.writerow(row)

    logger.info("Exported %d opportunities to %s", len(opportunities), output_path)
    return output_path
