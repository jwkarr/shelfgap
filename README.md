# ShelfGap

**Multi-marketplace arbitrage scanner.** Finds low-competition, high-demand listings with supply gaps across Walmart, Amazon, and eBay. Scores opportunities and alerts in real-time.

ShelfGap scans Walmart for products with only 1-3 sellers, cross-references demand signals from Amazon (via Keepa) and sold comps from eBay, matches against distributor catalogs, scores every opportunity across 6 dimensions, and fires alerts to Telegram/Discord when it finds a hot deal.

---

## How It Works

```
┌─────────────────────────────────────────────────────────────┐
│                     DATA COLLECTION LAYER                    │
├──────────────┬──────────────┬──────────────┬────────────────┤
│  Walmart     │  Amazon      │  eBay        │  Distributor   │
│  Scraper     │  Keepa API   │  Browse API  │  CSV Feeds     │
│  (omkarcloud)│  (BSR/price) │  (sold data) │  (wholesale)   │
└──────┬───────┴──────┬───────┴──────┬───────┴───────┬────────┘
       │              │              │               │
       ▼              ▼              ▼               ▼
┌─────────────────────────────────────────────────────────────┐
│                     UNIFIED PRODUCT DB                        │
│  PostgreSQL — keyed on UPC/EAN                               │
│  products · price_history · walmart_offers · distributor_cat │
└──────────────────────┬──────────────────────────────────────┘
                       │
       ┌───────────────┼───────────────┐
       ▼               ▼               ▼
   ┌────────┐   ┌───────────┐   ┌───────────┐
   │ Filter │   │  Enrich   │   │   Match   │
   │sellers │   │ Amazon +  │   │distributor│
   │price   │   │ eBay data │   │ catalogs  │
   │brands  │   │ via UPC   │   │ via UPC   │
   └───┬────┘   └─────┬─────┘   └─────┬─────┘
       └───────────────┼───────────────┘
                       ▼
              ┌─────────────────┐
              │  6-Dimension    │
              │  Scorer         │
              │                 │
              │  Profit    0.30 │
              │  STR       0.20 │
              │  Compete   0.15 │
              │  Demand    0.15 │
              │  OOS gaps  0.10 │
              │  Supply    0.10 │
              └────────┬────────┘
                       ▼
              ┌─────────────────┐
              │  Decision       │
              │                 │
              │  >= 75 → HOT    │
              │  >= 55 → WATCH  │
              │  <  55 → PASS   │
              └────────┬────────┘
                       ▼
              ┌─────────────────┐
              │  Alerts         │
              │  Telegram       │
              │  Discord        │
              └─────────────────┘
```

## Two Lanes

### Lane 1 — Online Arbitrage / Clearance Flips
Scan Walmart clearance, rollbacks, and low-seller listings. Cross-reference Amazon and eBay to find profitable resale opportunities. No store visits unless it's a screaming deal (>50% margin).

### Lane 2 — Distributor / Wholesale Supply
Load distributor catalogs, match against high-scoring Walmart listings, and identify products where you can supply at a margin as an authorized seller.

Both lanes feed each other — Lane 1 intelligence (what's selling with few suppliers) informs Lane 2 sourcing decisions.

---

## Quick Start

### Prerequisites

- Python 3.11+
- [omkarcloud/walmart-scraper](https://github.com/omkarcloud/walmart-scraper) running locally
- PostgreSQL (optional — for price history persistence)
- Keepa API key ($19/mo) — for Amazon BSR/price data
- eBay Developer account (free) — for Browse API access

### Install

```bash
git clone https://github.com/jwkarr/shelfgap.git
cd shelfgap
pip install -e ".[dev]"
cp .env.example .env
# Edit .env with your API keys
```

### Run

```bash
# Scan Walmart clearance deals
shelfgap clearance --pages 5

# Scan a specific category
shelfgap category "976759" --pages 10

# Search for specific products
shelfgap search "bluetooth speaker" --pages 3

# Load a distributor catalog
shelfgap load-distributor catalog.csv --name "DistributorX"

# Verbose mode
shelfgap clearance -v
```

---

## Configuration

All configuration is via environment variables (see `.env.example`):

| Variable | Required | Description |
|---|---|---|
| `WALMART_SCRAPER_URL` | Yes | URL of your walmart-scraper instance |
| `KEEPA_API_KEY` | No* | Keepa API key for Amazon data |
| `EBAY_CLIENT_ID` | No* | eBay OAuth2 client ID |
| `EBAY_CLIENT_SECRET` | No* | eBay OAuth2 client secret |
| `DATABASE_URL` | No | PostgreSQL connection string |
| `TELEGRAM_BOT_TOKEN` | No | Telegram bot token for alerts |
| `TELEGRAM_CHAT_IDS` | No | Comma-separated Telegram chat IDs |
| `DISCORD_WEBHOOK_URL` | No | Discord webhook for alerts |
| `CATEGORIES_BLACKLIST` | No | Comma-separated category names to skip |
| `BRANDS_BLACKLIST` | No | Comma-separated brand names to skip |

*The scanner works with just the Walmart scraper, but cross-marketplace enrichment requires Keepa and/or eBay credentials.

---

## Scoring System

Every opportunity is scored across 6 dimensions (0-100 each), weighted and combined:

| Dimension | Weight | What it measures | Why it matters |
|---|---|---|---|
| **Profit** | 30% | ROI + margin after all fees | No margin = no deal |
| **Sell-through** | 20% | eBay sold/active ratio | High STR = liquid market |
| **Competition** | 15% | Walmart seller count | 1-3 sellers = opportunity |
| **Demand** | 15% | Amazon BSR rank | Lower BSR = faster sales |
| **Stock instability** | 10% | OOS frequency over 30 days | Frequent OOS = supply gap |
| **Supply available** | 10% | Found in distributor catalog | Wholesale = repeatable margin |

### Decision Routing

| Score | Decision | Action |
|---|---|---|
| >= 75 | **HOT** | Immediate Telegram/Discord alert |
| >= 55 | **WATCH** | Daily digest |
| < 55 | **PASS** | Logged only |

### Opportunity Types

| Type | Trigger | Description |
|---|---|---|
| `screaming_deal` | Clearance + margin >= 50% | Go buy it now |
| `supply_gap` | <= 3 sellers + frequent OOS | Low competition, high demand |
| `wholesale_opp` | Found in distributor catalog | Repeatable wholesale margin |
| `clearance_flip` | Default for clearance items | Standard arbitrage flip |

---

## Project Structure

```
shelfgap/
├── shelfgap/
│   ├── collectors/          # Data collection from each source
│   │   ├── walmart.py       # Wraps omkarcloud/walmart-scraper API
│   │   ├── keepa.py         # Amazon data via Keepa API
│   │   ├── ebay.py          # eBay Browse API for sold comps
│   │   └── distributor.py   # CSV/TSV distributor catalog loader
│   ├── enrichers/           # Cross-marketplace data enrichment
│   │   ├── amazon_enricher.py
│   │   ├── ebay_enricher.py
│   │   └── distributor_enricher.py
│   ├── scoring/             # Profit calc + 6-dimension scorer
│   │   ├── profit_calculator.py
│   │   ├── scorer.py
│   │   └── decision.py
│   ├── pipeline/            # 7-step orchestrator
│   │   └── orchestrator.py
│   ├── alerts/              # Telegram + Discord notifications
│   │   ├── telegram.py
│   │   └── discord.py
│   ├── models/              # Data models (frozen dataclasses)
│   │   ├── product.py       # Unified product across marketplaces
│   │   ├── profit.py        # Profit calculation I/O
│   │   ├── opportunity.py   # Scored opportunity output
│   │   └── distributor.py   # Distributor catalog product
│   ├── db/
│   │   └── schema.sql       # PostgreSQL schema
│   ├── config/
│   │   └── settings.py      # Env-var driven config
│   └── cli.py               # CLI entry point
├── tests/
│   └── test_profit_calculator.py
├── data/
│   └── distributor_feeds/   # Drop CSV catalogs here
├── scripts/                 # Utility scripts
├── .env.example
├── pyproject.toml
└── README.md
```

---

## Roadmap

### Phase 1 — Foundation (current)
- [x] Project structure + models
- [x] Walmart collector (wraps omkarcloud/walmart-scraper)
- [x] Keepa collector stub
- [x] eBay Browse API collector
- [x] Distributor CSV loader
- [x] Profit calculator with full fee model
- [x] 6-dimension scorer
- [x] Decision engine (HOT/WATCH/PASS)
- [x] Pipeline orchestrator
- [x] CLI entry point
- [x] Telegram + Discord alerts

### Phase 2 — Persistence + History
- [ ] PostgreSQL integration (SQLAlchemy or raw psycopg)
- [ ] Price history tracking (poll + store snapshots)
- [ ] OOS event detection from price history
- [ ] Stock instability scoring from real data

### Phase 3 — Scheduling + Scale
- [ ] APScheduler or cron-based scan scheduling
- [ ] Different scan frequencies per type (clearance=2h, category=4h, distributor=weekly)
- [ ] Proxy rotation for high-volume scanning
- [ ] Rate limiter with daily API budget tracking

### Phase 4 — Intelligence
- [ ] Buy Box rotation tracking
- [ ] Price trend detection (rising/falling/stable)
- [ ] Category-level opportunity heatmaps
- [ ] Brand gating / IP risk detection
- [ ] Restricted category warnings

### Phase 5 — Walmart Supplier Integration
- [ ] Walmart Marketplace API integration (list/manage inventory)
- [ ] Automated repricing based on competition
- [ ] Inventory sync from distributor catalogs
- [ ] Order management

### Phase 6 — Dashboard
- [ ] Web UI for browsing/filtering opportunities
- [ ] Real-time score updates
- [ ] Historical charts (price, seller count, stock)
- [ ] CSV export for VA handoff

---

## Credits

Built on the shoulders of:
- [omkarcloud/walmart-scraper](https://github.com/omkarcloud/walmart-scraper) — Walmart data collection
- [BlekSoft/MarketDelta](https://github.com/BlekSoft/MarketDelta-Ebay-Arbitrage-Engine) — Pipeline architecture inspiration
- [JohnnyQN/amazon-arbitrage-sourcing-platform](https://github.com/JohnnyQN/amazon-arbitrage-sourcing-platform) — Profit calculator patterns

## License

MIT
