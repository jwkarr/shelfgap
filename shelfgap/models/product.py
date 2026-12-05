"""Core product models — marketplace-agnostic, keyed on UPC."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


class Marketplace(str, Enum):
    WALMART = "walmart"
    AMAZON = "amazon"
    EBAY = "ebay"


class StockStatus(str, Enum):
    IN_STOCK = "in_stock"
    OUT_OF_STOCK = "out_of_stock"
    LOW_STOCK = "low_stock"
    UNKNOWN = "unknown"


@dataclass(frozen=True, kw_only=True)
class SellerOffer:
    """A single seller's offer on a listing."""

    seller_id: str
    seller_name: str
    seller_type: str  # "walmart", "marketplace", "wfs"
    price: float
    shipping_price: float = 0.0
    condition: str = "new"
    is_in_stock: bool = True
    is_buy_box: bool = False
    is_pro_seller: bool = False
    arrives_by: str | None = None


@dataclass(frozen=True, kw_only=True)
class PriceSnapshot:
    """Point-in-time price record for history tracking."""

    marketplace: Marketplace
    price: float
    seller_count: int
    stock_status: StockStatus
    captured_at: datetime


@dataclass(kw_only=True)
class Product:
    """Unified product representation across marketplaces."""

    # Identifiers
    upc: str
    walmart_id: str | None = None
    asin: str | None = None
    ebay_epid: str | None = None

    # Core info
    title: str = ""
    brand: str = ""
    category: str = ""
    category_path: list[str] = field(default_factory=list)
    image_url: str = ""

    # Walmart-specific (from scraper)
    walmart_price: float | None = None
    walmart_was_price: float | None = None
    walmart_seller_count: int | None = None
    walmart_offers: list[SellerOffer] = field(default_factory=list)
    walmart_stock_status: StockStatus = StockStatus.UNKNOWN
    walmart_stock_note: str = ""
    is_clearance: bool = False
    is_rollback: bool = False

    # Amazon-specific (from Keepa)
    amazon_price: float | None = None
    amazon_bsr: int | None = None
    amazon_seller_count: int | None = None
    amazon_buy_box_price: float | None = None
    amazon_category: str = ""

    # eBay-specific (from Browse API)
    ebay_median_sold_price: float | None = None
    ebay_active_listings: int | None = None
    ebay_sold_count_30d: int | None = None

    # Price history (populated from DB)
    price_history: list[PriceSnapshot] = field(default_factory=list)

    # Metadata
    first_seen: datetime | None = None
    last_updated: datetime | None = None
