"""Enriches a Product with Amazon data via Keepa."""

from __future__ import annotations

import logging

from shelfgap.collectors.keepa import KeepaCollector
from shelfgap.models.product import Product

logger = logging.getLogger(__name__)


class AmazonEnricher:
    def __init__(self, collector: KeepaCollector | None = None) -> None:
        self.collector = collector or KeepaCollector()

    def enrich(self, product: Product) -> Product:
        """Add Amazon pricing, BSR, and seller count to a product."""
        if not product.upc:
            return product

        data = self.collector.lookup_by_upc(product.upc)
        if not data:
            logger.debug("No Amazon match for UPC %s", product.upc)
            return product

        product.asin = data.get("asin")
        product.amazon_price = data.get("price")
        product.amazon_bsr = data.get("bsr")
        product.amazon_seller_count = data.get("seller_count")
        product.amazon_buy_box_price = data.get("buy_box_price")
        product.amazon_category = data.get("category", "")
        return product

    def close(self) -> None:
        self.collector.close()
