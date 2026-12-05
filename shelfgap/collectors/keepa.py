"""Amazon data collector via Keepa API."""

from __future__ import annotations

import logging
from dataclasses import dataclass

import httpx

from shelfgap.config import get_settings

logger = logging.getLogger(__name__)

KEEPA_BASE = "https://api.keepa.com"


@dataclass
class KeepaCollector:
    """Fetches Amazon product data (BSR, price history, seller count) from Keepa."""

    api_key: str | None = None
    _client: httpx.Client | None = None

    def __post_init__(self) -> None:
        if self.api_key is None:
            self.api_key = get_settings().keepa.api_key

    @property
    def client(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(base_url=KEEPA_BASE, timeout=30.0)
        return self._client

    def close(self) -> None:
        if self._client:
            self._client.close()

    def lookup_by_upc(self, upc: str) -> dict | None:
        """Look up an Amazon product by UPC/EAN and return enrichment data.

        Returns dict with keys: asin, price, bsr, seller_count, buy_box_price,
        category, title. Returns None if not found or API error.
        """
        if not self.api_key:
            logger.warning("Keepa API key not configured")
            return None

        resp = self.client.get(
            "/product",
            params={
                "key": self.api_key,
                "domain": "1",  # US
                "code": upc,
            },
        )
        if resp.status_code != 200:
            logger.warning("Keepa lookup for UPC %s returned %s", upc, resp.status_code)
            return None

        data = resp.json()
        products = data.get("products", [])
        if not products:
            return None

        product = products[0]
        csv_data = product.get("csv", [])

        # Keepa csv indices: 0=Amazon, 1=New, 2=Used, 3=Sales Rank, etc.
        current_price = self._last_value(csv_data, 0)
        current_bsr = self._last_value(csv_data, 3)
        new_offer_count = self._last_value(csv_data, 11)

        return {
            "asin": product.get("asin", ""),
            "price": current_price / 100 if current_price and current_price > 0 else None,
            "bsr": current_bsr if current_bsr and current_bsr > 0 else None,
            "seller_count": new_offer_count if new_offer_count and new_offer_count > 0 else None,
            "buy_box_price": self._last_value(csv_data, 18),
            "category": product.get("categoryTree", [{}])[-1].get("name", "") if product.get("categoryTree") else "",
            "title": product.get("title", ""),
        }

    @staticmethod
    def _last_value(csv_data: list, index: int) -> int | None:
        """Extract the most recent value from a Keepa CSV array."""
        if not csv_data or index >= len(csv_data):
            return None
        series = csv_data[index]
        if not series or len(series) < 2:
            return None
        # Keepa format: [time0, val0, time1, val1, ...]
        return series[-1]
