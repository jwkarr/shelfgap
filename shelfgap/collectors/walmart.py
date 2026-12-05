"""Walmart data collector — wraps the omkarcloud/walmart-scraper local API."""

from __future__ import annotations

import logging
from dataclasses import dataclass

import httpx

from shelfgap.config import get_settings
from shelfgap.models.product import (
    Marketplace,
    PriceSnapshot,
    Product,
    SellerOffer,
    StockStatus,
)

logger = logging.getLogger(__name__)


def _map_stock_status(raw: str | None) -> StockStatus:
    if not raw:
        return StockStatus.UNKNOWN
    raw = raw.lower()
    if "out" in raw:
        return StockStatus.OUT_OF_STOCK
    if "low" in raw:
        return StockStatus.LOW_STOCK
    if "in" in raw:
        return StockStatus.IN_STOCK
    return StockStatus.UNKNOWN


@dataclass
class WalmartCollector:
    """Talks to the self-hosted walmart-scraper API."""

    base_url: str | None = None
    _client: httpx.Client | None = None

    def __post_init__(self) -> None:
        if self.base_url is None:
            self.base_url = get_settings().walmart.base_url

    @property
    def client(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(
                base_url=self.base_url,
                timeout=30.0,
            )
        return self._client

    def close(self) -> None:
        if self._client:
            self._client.close()

    # --- Public API ---

    def get_product(self, product_id: str) -> Product | None:
        """Fetch full product details by Walmart item ID."""
        resp = self.client.get("/products/details", params={"product": product_id})
        if resp.status_code != 200:
            logger.warning("Walmart product %s returned %s", product_id, resp.status_code)
            return None
        data = resp.json()
        return self._parse_product(data)

    def get_offers(self, product_id: str) -> list[SellerOffer]:
        """Fetch all seller offers for a product."""
        resp = self.client.get("/products/offers", params={"product": product_id})
        if resp.status_code != 200:
            return []
        data = resp.json()
        return [self._parse_offer(o) for o in data.get("offers", [])]

    def search_products(
        self,
        query: str,
        *,
        in_stock: bool = True,
        min_price: float | None = None,
        max_price: float | None = None,
        page: int = 1,
    ) -> list[Product]:
        """Search Walmart by keyword with filters."""
        params: dict = {"query": query, "page": page}
        if in_stock:
            params["in_stock"] = "true"
        if min_price is not None:
            params["min_price"] = str(min_price)
        if max_price is not None:
            params["max_price"] = str(max_price)

        resp = self.client.get("/products/search", params=params)
        if resp.status_code != 200:
            return []
        data = resp.json()
        return [self._parse_listing(item) for item in data.get("products", [])]

    def get_deals(
        self,
        *,
        deal_type: str = "clearance",
        page: int = 1,
    ) -> list[Product]:
        """Fetch deals/clearance/rollbacks."""
        resp = self.client.get("/deals/list", params={"deal_type": deal_type, "page": page})
        if resp.status_code != 200:
            return []
        data = resp.json()
        is_clearance = deal_type == "clearance"
        is_rollback = deal_type == "rollback"
        return [
            self._parse_listing(item, is_clearance=is_clearance, is_rollback=is_rollback)
            for item in data.get("products", [])
        ]

    def get_category_products(
        self,
        category_id: str,
        *,
        page: int = 1,
    ) -> list[Product]:
        """Browse products in a category."""
        resp = self.client.get("/categories/products", params={"category": category_id, "page": page})
        if resp.status_code != 200:
            return []
        data = resp.json()
        return [self._parse_listing(item) for item in data.get("products", [])]

    # --- Parsers ---

    def _parse_product(self, data: dict) -> Product:
        seller = data.get("seller") or {}
        return Product(
            upc=data.get("upc", ""),
            walmart_id=str(data.get("id", "")),
            title=data.get("title", ""),
            brand=data.get("brand", ""),
            category=data.get("category", ""),
            category_path=[c.get("name", "") for c in data.get("category_path", [])],
            image_url=data.get("image", ""),
            walmart_price=data.get("price"),
            walmart_was_price=data.get("was_price"),
            walmart_seller_count=data.get("offers_count"),
            walmart_stock_status=_map_stock_status(data.get("availability")),
            walmart_stock_note=data.get("stock_note", ""),
            is_clearance=data.get("is_clearance", False),
            is_rollback=data.get("is_rollback", False),
        )

    def _parse_listing(
        self,
        item: dict,
        *,
        is_clearance: bool = False,
        is_rollback: bool = False,
    ) -> Product:
        # The listing API uses "name" for title and "other_offers_count" for seller count.
        # UPC is not available on listing results — only on product detail pages.
        seller_count = item.get("other_offers_count")
        if seller_count is not None:
            seller_count = seller_count + 1  # other_offers_count is *additional* sellers

        return Product(
            upc=item.get("upc", ""),
            walmart_id=str(item.get("id", "")),
            title=item.get("name", "") or item.get("title", ""),
            brand=item.get("brand", ""),
            category=item.get("product_type", ""),
            walmart_price=item.get("price"),
            walmart_was_price=item.get("was_price"),
            walmart_seller_count=seller_count,
            walmart_stock_status=_map_stock_status(item.get("availability")),
            walmart_stock_note=item.get("stock_note", ""),
            is_clearance=is_clearance or item.get("is_clearance", False),
            is_rollback=is_rollback or item.get("is_rollback", False),
        )

    def _parse_offer(self, data: dict) -> SellerOffer:
        seller = data.get("seller") or {}
        return SellerOffer(
            seller_id=str(seller.get("id", "")),
            seller_name=seller.get("name", ""),
            seller_type=seller.get("type", ""),
            price=data.get("price", 0.0),
            shipping_price=data.get("shipping_price", 0.0),
            condition=data.get("condition", "new"),
            is_in_stock=data.get("is_in_stock", True),
            is_pro_seller=seller.get("is_pro_seller", False),
        )
