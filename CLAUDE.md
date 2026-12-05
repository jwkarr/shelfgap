# ShelfGap — Development Notes

## What This Is
Multi-marketplace arbitrage scanner. Scans Walmart for low-competition, high-demand listings, cross-references Amazon + eBay, matches distributor catalogs, scores opportunities, and alerts via Telegram/Discord.

## Architecture
- **Collectors** pull data (Walmart scraper, Keepa, eBay Browse API, distributor CSVs)
- **Enrichers** add cross-marketplace data to products by UPC
- **Scoring** does profit calc + 6-dimension weighted scoring
- **Pipeline** orchestrates the 7-step flow: Collect → Filter → Enrich → Match → Score → Decide → Alert
- **Models** are frozen dataclasses keyed on UPC

## Key Dependencies
- `omkarcloud/walmart-scraper` must be running locally (default: localhost:8000)
- Keepa API ($19/mo) for Amazon BSR/price data
- eBay Browse API (free, needs OAuth2 app)
- PostgreSQL for persistence (Phase 2)

## Running
```bash
pip install -e ".[dev]"
shelfgap clearance --pages 5
shelfgap search "bluetooth speaker"
```

## Testing
```bash
pytest
```
