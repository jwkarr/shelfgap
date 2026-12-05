"""Central configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache


@dataclass(frozen=True)
class WalmartScraperConfig:
    """Connection settings for the omkarcloud/walmart-scraper instance."""

    base_url: str = "http://localhost:8000"
    proxy: str | None = None
    cache_enabled: bool = True
    block_hold_seconds: int = 300


@dataclass(frozen=True)
class KeepaConfig:
    """Keepa API credentials and limits."""

    api_key: str = ""
    tokens_per_minute: int = 10


@dataclass(frozen=True)
class EbayConfig:
    """eBay Browse API OAuth2 credentials."""

    client_id: str = ""
    client_secret: str = ""
    marketplace: str = "EBAY_US"


@dataclass(frozen=True)
class DatabaseConfig:
    """PostgreSQL connection."""

    url: str = "postgresql://localhost:5432/shelfgap"


@dataclass(frozen=True)
class AlertConfig:
    """Telegram and Discord alert settings."""

    telegram_bot_token: str = ""
    telegram_chat_ids: list[str] = field(default_factory=list)
    discord_webhook_url: str = ""


@dataclass(frozen=True)
class ScoringConfig:
    """Weights and thresholds for the 6-dimension scorer."""

    # Weights (must sum to 1.0)
    w_profit: float = 0.30
    w_sell_through: float = 0.20
    w_competition: float = 0.15
    w_demand: float = 0.15
    w_stock_instability: float = 0.10
    w_supply_available: float = 0.10

    # Decision thresholds
    hot_deal_threshold: float = 75.0
    watch_threshold: float = 55.0

    # Hard kills
    min_margin_pct: float = 0.0
    max_seller_count: int = 3


@dataclass(frozen=True)
class ScanConfig:
    """Scan schedules and filters."""

    # How often each scan type runs (seconds)
    arbitrage_interval: int = 4 * 3600       # 4 hours
    clearance_interval: int = 2 * 3600       # 2 hours
    distributor_refresh_interval: int = 7 * 86400  # weekly

    # Filters
    min_price: float = 5.0
    max_price: float = 500.0
    max_sellers: int = 3
    categories_blacklist: list[str] = field(default_factory=list)
    brands_blacklist: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Settings:
    walmart: WalmartScraperConfig = field(default_factory=WalmartScraperConfig)
    keepa: KeepaConfig = field(default_factory=KeepaConfig)
    ebay: EbayConfig = field(default_factory=EbayConfig)
    database: DatabaseConfig = field(default_factory=DatabaseConfig)
    alerts: AlertConfig = field(default_factory=AlertConfig)
    scoring: ScoringConfig = field(default_factory=ScoringConfig)
    scan: ScanConfig = field(default_factory=ScanConfig)


def _parse_list(value: str) -> list[str]:
    """Parse a comma-separated env var into a list."""
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Build Settings from environment variables."""
    env = os.environ.get

    return Settings(
        walmart=WalmartScraperConfig(
            base_url=env("WALMART_SCRAPER_URL", "http://localhost:8000"),
            proxy=env("WALMART_PROXY"),
            cache_enabled=env("WALMART_CACHE", "1") == "1",
        ),
        keepa=KeepaConfig(
            api_key=env("KEEPA_API_KEY", ""),
            tokens_per_minute=int(env("KEEPA_TOKENS_PER_MIN", "10")),
        ),
        ebay=EbayConfig(
            client_id=env("EBAY_CLIENT_ID", ""),
            client_secret=env("EBAY_CLIENT_SECRET", ""),
            marketplace=env("EBAY_MARKETPLACE", "EBAY_US"),
        ),
        database=DatabaseConfig(
            url=env("DATABASE_URL", "postgresql://localhost:5432/shelfgap"),
        ),
        alerts=AlertConfig(
            telegram_bot_token=env("TELEGRAM_BOT_TOKEN", ""),
            telegram_chat_ids=_parse_list(env("TELEGRAM_CHAT_IDS", "")),
            discord_webhook_url=env("DISCORD_WEBHOOK_URL", ""),
        ),
        scoring=ScoringConfig(),
        scan=ScanConfig(
            categories_blacklist=_parse_list(env("CATEGORIES_BLACKLIST", "")),
            brands_blacklist=_parse_list(env("BRANDS_BLACKLIST", "")),
        ),
    )
