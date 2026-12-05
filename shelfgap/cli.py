"""ShelfGap CLI — entry point for running scans."""

from __future__ import annotations

import argparse
import logging
import sys

from shelfgap.collectors.distributor import DistributorCollector
from shelfgap.pipeline.orchestrator import Pipeline, export_csv
from shelfgap.pipeline.scheduler import Scheduler


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="shelfgap",
        description="ShelfGap -- Multi-marketplace arbitrage scanner",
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
    clearance.add_argument("--csv", action="store_true", help="Export results to CSV")
    clearance.add_argument("--out", type=str, default=None, help="CSV output path")

    # Rollback scan
    rollback = sub.add_parser("rollback", help="Scan Walmart rollback deals")
    rollback.add_argument("--pages", type=int, default=5, help="Max pages to scan")
    rollback.add_argument("--csv", action="store_true", help="Export results to CSV")
    rollback.add_argument("--out", type=str, default=None, help="CSV output path")

    # Category scan
    category = sub.add_parser("category", help="Scan a Walmart category")
    category.add_argument("category_id", help="Walmart category ID")
    category.add_argument("--pages", type=int, default=10)
    category.add_argument("--csv", action="store_true", help="Export results to CSV")
    category.add_argument("--out", type=str, default=None, help="CSV output path")

    # Search scan
    search = sub.add_parser("search", help="Scan Walmart search results")
    search.add_argument("query", help="Search query")
    search.add_argument("--pages", type=int, default=5)
    search.add_argument("--csv", action="store_true", help="Export results to CSV")
    search.add_argument("--out", type=str, default=None, help="CSV output path")

    # Load distributor catalog
    load_dist = sub.add_parser("load-distributor", help="Load a distributor CSV catalog")
    load_dist.add_argument("file", help="Path to CSV file")
    load_dist.add_argument("--name", required=True, help="Distributor name")
    load_dist.add_argument("--delimiter", default=",", help="CSV delimiter")

    # Daemon / scheduler mode
    daemon = sub.add_parser("daemon", help="Run scheduled scans on a loop")
    daemon.add_argument(
        "--clearance-interval", type=int, default=7200,
        help="Clearance scan interval in seconds (default: 7200 = 2h)",
    )
    daemon.add_argument(
        "--rollback-interval", type=int, default=14400,
        help="Rollback scan interval in seconds (default: 14400 = 4h)",
    )
    daemon.add_argument("--pages", type=int, default=5, help="Max pages per scan")
    daemon.add_argument(
        "--search", action="append", default=[],
        help="Add a recurring search query (can be used multiple times)",
    )
    daemon.add_argument(
        "--search-interval", type=int, default=14400,
        help="Search scan interval in seconds (default: 14400 = 4h)",
    )
    daemon.add_argument("--no-export", action="store_true", help="Don't auto-export CSVs")

    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    if not args.command:
        parser.print_help()
        sys.exit(1)

    if args.command == "daemon":
        _run_daemon(args)
        return

    pipeline = Pipeline()

    try:
        opps = None

        if args.command == "clearance":
            opps = pipeline.run_clearance_scan(max_pages=args.pages)

        elif args.command == "rollback":
            opps = pipeline.run_rollback_scan(max_pages=args.pages)

        elif args.command == "category":
            opps = pipeline.run_category_scan(args.category_id, max_pages=args.pages)

        elif args.command == "search":
            opps = pipeline.run_search_scan(args.query, max_pages=args.pages)

        elif args.command == "load-distributor":
            collector = DistributorCollector(
                distributor_name=args.name,
                delimiter=args.delimiter,
            )
            products = collector.load_file(args.file)
            pipeline.distributor_enricher.load_catalog(products)
            print(f"Loaded {len(products)} products from {args.name}")

        if opps is not None:
            _print_results(opps)
            if getattr(args, "csv", False) or getattr(args, "out", None):
                path = export_csv(opps, args.out)
                print(f"\nExported to: {path}")

    finally:
        pipeline.close()


def _run_daemon(args) -> None:
    """Start the scheduler daemon."""
    scheduler = Scheduler(export_results=not args.no_export)

    scheduler.add_job("clearance", interval=args.clearance_interval, max_pages=args.pages)
    scheduler.add_job("rollback", interval=args.rollback_interval, max_pages=args.pages)

    for query in args.search:
        scheduler.add_job(f"search:{query}", interval=args.search_interval, max_pages=args.pages)

    print(f"Starting ShelfGap daemon with {len(scheduler._jobs)} jobs...")
    print("Press Ctrl+C to stop.\n")
    scheduler.run()


def _print_results(opps: list) -> None:
    """Print opportunity results to stdout."""
    if not opps:
        print("No opportunities found.")
        return

    hot = [o for o in opps if o.decision.value == "hot"]
    watch = [o for o in opps if o.decision.value == "watch"]

    print(f"\n{'='*70}")
    print(f"  RESULTS: {len(opps)} opportunities ({len(hot)} HOT, {len(watch)} WATCH)")
    print(f"{'='*70}\n")

    for opp in opps:
        if opp.decision.value == "pass":
            continue
        tag = {"hot": "[HOT]", "watch": "[WATCH]"}.get(opp.decision.value, "")
        print(f"{tag} [{opp.score_overall:.0f}] {opp.title[:65]}")
        print(f"   Buy: ${opp.buy_price:.2f} ({opp.buy_marketplace}) -> Sell: ${opp.sell_price:.2f} ({opp.sell_marketplace})")
        print(f"   Profit: ${opp.net_profit:.2f} | ROI: {opp.roi_pct:.1f}% | Margin: {opp.margin_pct:.1f}% | Sellers: {opp.seller_count}")
        print(f"   Type: {opp.opportunity_type.value} | {opp.product_url}")
        print()


if __name__ == "__main__":
    main()
