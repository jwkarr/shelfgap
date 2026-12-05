"""ShelfGap CLI — entry point for running scans."""

from __future__ import annotations

import argparse
import logging
import sys

from shelfgap.collectors.distributor import DistributorCollector
from shelfgap.pipeline.orchestrator import Pipeline


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="shelfgap",
        description="ShelfGap — Multi-marketplace arbitrage scanner",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Enable debug logging",
    )

    sub = parser.add_subparsers(dest="command")

    # Clearance scan
    clearance = sub.add_parser("clearance", help="Scan Walmart clearance deals")
    clearance.add_argument("--pages", type=int, default=5, help="Max pages to scan")

    # Category scan
    category = sub.add_parser("category", help="Scan a Walmart category")
    category.add_argument("category_id", help="Walmart category ID")
    category.add_argument("--pages", type=int, default=10)

    # Search scan
    search = sub.add_parser("search", help="Scan Walmart search results")
    search.add_argument("query", help="Search query")
    search.add_argument("--pages", type=int, default=5)

    # Load distributor catalog
    load_dist = sub.add_parser("load-distributor", help="Load a distributor CSV catalog")
    load_dist.add_argument("file", help="Path to CSV file")
    load_dist.add_argument("--name", required=True, help="Distributor name")
    load_dist.add_argument("--delimiter", default=",", help="CSV delimiter")

    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    if not args.command:
        parser.print_help()
        sys.exit(1)

    pipeline = Pipeline()

    try:
        if args.command == "clearance":
            opps = pipeline.run_clearance_scan(max_pages=args.pages)
            _print_results(opps)

        elif args.command == "category":
            opps = pipeline.run_category_scan(args.category_id, max_pages=args.pages)
            _print_results(opps)

        elif args.command == "search":
            opps = pipeline.run_search_scan(args.query, max_pages=args.pages)
            _print_results(opps)

        elif args.command == "load-distributor":
            collector = DistributorCollector(
                distributor_name=args.name,
                delimiter=args.delimiter,
            )
            products = collector.load_file(args.file)
            pipeline.distributor_enricher.load_catalog(products)
            print(f"Loaded {len(products)} products from {args.name}")

    finally:
        pipeline.close()


def _print_results(opps: list) -> None:
    """Print opportunity results to stdout."""
    if not opps:
        print("No opportunities found.")
        return

    hot = [o for o in opps if o.decision.value == "hot"]
    watch = [o for o in opps if o.decision.value == "watch"]

    print(f"\n{'='*60}")
    print(f"  RESULTS: {len(opps)} opportunities ({len(hot)} HOT, {len(watch)} WATCH)")
    print(f"{'='*60}\n")

    for opp in opps:
        if opp.decision.value == "pass":
            continue
        tag = {"hot": "[HOT]", "watch": "[WATCH]"}.get(opp.decision.value, "")
        print(f"{tag} [{opp.score_overall:.0f}] {opp.title[:60]}")
        print(f"   Buy: ${opp.buy_price:.2f} ({opp.buy_marketplace}) -> Sell: ${opp.sell_price:.2f} ({opp.sell_marketplace})")
        print(f"   Profit: ${opp.net_profit:.2f} | ROI: {opp.roi_pct:.1f}% | Sellers: {opp.seller_count}")
        print(f"   Type: {opp.opportunity_type.value}")
        print()


if __name__ == "__main__":
    main()
