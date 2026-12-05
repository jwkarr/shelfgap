"""Enriches a Product with eBay market data."""

from __future__ import annotations

import logging

from shelfgap.collectors.ebay import EbayCollector
from shelfgap.models.product import Product

logger = logging.getLogger(__name__)


class EbayEnricher:
    def __init__(self, collector: EbayCollector | None = None) -> None:
        self.collector = collector or EbayCollector()

    def enrich(self, product: Product) -> Product:
        """Add eBay median price, active listings, and sold count."""
        if not product.upc:
            return product

        data = self.collector.lookup_by_upc(product.upc)
        if not data:
            logger.debug("No eBay data for UPC %s", product.upc)
            return product

        product.ebay_median_sold_price = data.get("median_price")
        product.ebay_active_listings = data.get("active_listings")
        # Note: sold count requires eBay completed listings API or RapidAPI
        return product

    def close(self) -> None:
        self.collector.close()
