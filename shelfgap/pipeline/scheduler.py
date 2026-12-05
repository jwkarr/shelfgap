"""Scan scheduler — runs scans on configurable intervals."""

from __future__ import annotations

import logging
import signal
import time
from dataclasses import dataclass, field
from pathlib import Path

from shelfgap.config import get_settings
from shelfgap.pipeline.orchestrator import Pipeline, export_csv

logger = logging.getLogger(__name__)


@dataclass
class Scheduler:
    """Runs scan jobs on a loop with configurable intervals.

    Usage:
        scheduler = Scheduler()
        scheduler.add_job("clearance", interval=7200)       # every 2h
        scheduler.add_job("rollback", interval=14400)        # every 4h
        scheduler.add_job("search:bluetooth speaker", interval=14400)
        scheduler.run()
    """

    pipeline: Pipeline = field(default_factory=Pipeline)
    export_results: bool = True
    _jobs: list[dict] = field(default_factory=list)
    _running: bool = False

    def add_job(
        self,
        scan_type: str,
        *,
        interval: int = 7200,
        max_pages: int = 5,
    ) -> None:
        """Add a recurring scan job.

        scan_type: "clearance", "rollback", "search:<query>", or "category:<id>"
        interval: seconds between runs
        """
        self._jobs.append({
            "scan_type": scan_type,
            "interval": interval,
            "max_pages": max_pages,
            "last_run": 0.0,
        })
        logger.info("Added job: %s every %ds", scan_type, interval)

    def run(self) -> None:
        """Start the scheduler loop. Blocks until interrupted."""
        self._running = True

        def _handle_signal(signum, frame):
            logger.info("Received signal %s, shutting down...", signum)
            self._running = False

        signal.signal(signal.SIGINT, _handle_signal)
        signal.signal(signal.SIGTERM, _handle_signal)

        logger.info("=== Scheduler started with %d jobs ===", len(self._jobs))
        for job in self._jobs:
            logger.info("  - %s every %ds (max_pages=%d)", job["scan_type"], job["interval"], job["max_pages"])

        try:
            while self._running:
                now = time.time()
                for job in self._jobs:
                    if now - job["last_run"] >= job["interval"]:
                        self._run_job(job)
                        job["last_run"] = time.time()

                # Sleep 30s between checks
                for _ in range(30):
                    if not self._running:
                        break
                    time.sleep(1)

        finally:
            self.pipeline.close()
            logger.info("=== Scheduler stopped ===")

    def _run_job(self, job: dict) -> None:
        """Execute a single scan job."""
        scan_type = job["scan_type"]
        max_pages = job["max_pages"]

        try:
            if scan_type == "clearance":
                opps = self.pipeline.run_clearance_scan(max_pages=max_pages)
            elif scan_type == "rollback":
                opps = self.pipeline.run_rollback_scan(max_pages=max_pages)
            elif scan_type.startswith("search:"):
                query = scan_type.split(":", 1)[1]
                opps = self.pipeline.run_search_scan(query, max_pages=max_pages)
            elif scan_type.startswith("category:"):
                cat_id = scan_type.split(":", 1)[1]
                opps = self.pipeline.run_category_scan(cat_id, max_pages=max_pages)
            else:
                logger.error("Unknown scan type: %s", scan_type)
                return

            if self.export_results and opps:
                export_csv(opps)

        except Exception:
            logger.exception("Job %s failed", scan_type)
