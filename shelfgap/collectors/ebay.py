"""eBay data collector via Browse API — for sold comps and market pricing."""

from __future__ import annotations

import logging
import statistics
from dataclasses import dataclass

import httpx

from shelfgap.config import get_settings

logger = logging.getLogger(__name__)

EBAY_AUTH_URL = "https://api.ebay.com/identity/v1/oauth2/token"
EBAY_BROWSE_URL = "https://api.ebay.com/buy/browse/v1/item_summary/search"


@dataclass
class EbayCollector:
    """Fetches eBay market data for price comparison."""

    client_id: str | None = None
    client_secret: str | None = None
    marketplace: str | None = None
    _access_token: str | None = None
    _client: httpx.Client | None = None

    def __post_init__(self) -> None:
        cfg = get_settings().ebay
        if self.client_id is None:
            self.client_id = cfg.client_id
        if self.client_secret is None:
            self.client_secret = cfg.client_secret
        if self.marketplace is None:
            self.marketplace = cfg.marketplace

    @property
    def client(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(timeout=30.0)
        return self._client

    def close(self) -> None:
        if self._client:
            self._client.close()

    def _authenticate(self) -> str | None:
        """Get OAuth2 client credentials token."""
        if self._access_token:
            return self._access_token
        if not self.client_id or not self.client_secret:
            logger.warning("eBay credentials not configured")
            return None

        resp = self.client.post(
            EBAY_AUTH_URL,
            auth=(self.client_id, self.client_secret),
            data={"grant_type": "client_credentials", "scope": "https://api.ebay.com/oauth/api_scope"},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        if resp.status_code != 200:
            logger.error("eBay auth failed: %s", resp.status_code)
            return None

        self._access_token = resp.json().get("access_token")
        return self._access_token

    def lookup_by_upc(self, upc: str, *, condition: str = "NEW") -> dict | None:
        """Search eBay by UPC and return market summary.

        Returns dict with: median_price, active_listings, lowest_price, highest_price.
        """
        token = self._authenticate()
        if not token:
            return None

        resp = self.client.get(
            EBAY_BROWSE_URL,
            params={
                "q": upc,
                "filter": f"conditions:{{{condition}}},buyingOptions:{{FIXED_PRICE}}",
                "limit": "200",
            },
            headers={
                "Authorization": f"Bearer {token}",
                "X-EBAY-C-MARKETPLACE-ID": self.marketplace,
            },
        )
        if resp.status_code != 200:
            logger.warning("eBay search for UPC %s returned %s", upc, resp.status_code)
            return None

        data = resp.json()
        items = data.get("itemSummaries", [])
        if not items:
            return None

        prices = []
        for item in items:
            price_info = item.get("price", {})
            try:
                prices.append(float(price_info.get("value", 0)))
            except (ValueError, TypeError):
                continue

        prices = [p for p in prices if p > 0]
        if not prices:
            return None

        # IQR outlier removal (from bb-ebay-arbitrage pattern)
        prices = self._remove_outliers(prices)

        return {
            "median_price": statistics.median(prices),
            "active_listings": data.get("total", len(items)),
            "lowest_price": min(prices),
            "highest_price": max(prices),
            "sample_size": len(prices),
        }

    @staticmethod
    def _remove_outliers(prices: list[float]) -> list[float]:
        """Remove outliers using IQR method."""
        if len(prices) < 4:
            return prices
        sorted_prices = sorted(prices)
        q1_idx = len(sorted_prices) // 4
        q3_idx = 3 * len(sorted_prices) // 4
        q1 = sorted_prices[q1_idx]
        q3 = sorted_prices[q3_idx]
        iqr = q3 - q1
        lower = q1 - 1.5 * iqr
        upper = q3 + 1.5 * iqr
        return [p for p in prices if lower <= p <= upper]
