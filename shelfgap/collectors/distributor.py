"""Distributor catalog ingestion — CSV/TSV feed loader."""

from __future__ import annotations

import csv
import io
import logging
from dataclasses import dataclass
from pathlib import Path

from shelfgap.models.distributor import DistributorProduct

logger = logging.getLogger(__name__)

# Default column mapping — override per distributor
DEFAULT_COLUMN_MAP = {
    "upc": "upc",
    "sku": "sku",
    "title": "title",
    "brand": "brand",
    "wholesale_price": "wholesale_price",
    "msrp": "msrp",
    "case_pack": "case_pack",
    "category": "category",
    "in_stock": "in_stock",
}


@dataclass
class DistributorCollector:
    """Loads product catalogs from distributor CSV/TSV feeds."""

    distributor_name: str
    column_map: dict[str, str] | None = None
    delimiter: str = ","

    def __post_init__(self) -> None:
        if self.column_map is None:
            self.column_map = DEFAULT_COLUMN_MAP.copy()

    def load_file(self, path: str | Path) -> list[DistributorProduct]:
        """Load products from a local CSV/TSV file."""
        path = Path(path)
        if not path.exists():
            logger.error("Distributor feed not found: %s", path)
            return []

        with open(path, "r", encoding="utf-8-sig") as f:
            return self._parse_csv(f)

    def load_text(self, text: str) -> list[DistributorProduct]:
        """Load products from CSV text (e.g., from an HTTP download)."""
        return self._parse_csv(io.StringIO(text))

    def _parse_csv(self, stream) -> list[DistributorProduct]:
        reader = csv.DictReader(stream, delimiter=self.delimiter)
        products = []

        for row in reader:
            try:
                product = self._map_row(row)
                if product and product.upc:
                    products.append(product)
            except Exception:
                logger.debug("Skipping invalid row: %s", row, exc_info=True)
                continue

        logger.info("Loaded %d products from %s", len(products), self.distributor_name)
        return products

    def _map_row(self, row: dict) -> DistributorProduct | None:
        col = self.column_map

        upc = self._get(row, col.get("upc", ""))
        if not upc:
            return None

        price_str = self._get(row, col.get("wholesale_price", ""))
        if not price_str:
            return None

        try:
            wholesale_price = float(price_str.replace(",", ".").replace("$", "").strip())
        except ValueError:
            return None

        msrp_str = self._get(row, col.get("msrp", ""))
        msrp = None
        if msrp_str:
            try:
                msrp = float(msrp_str.replace(",", ".").replace("$", "").strip())
            except ValueError:
                pass

        in_stock_str = self._get(row, col.get("in_stock", "")).lower()
        in_stock = in_stock_str not in ("0", "false", "no", "out", "")

        return DistributorProduct(
            upc=upc.strip().zfill(12),  # Normalize UPC to 12 digits
            sku=self._get(row, col.get("sku", "")),
            title=self._get(row, col.get("title", "")),
            brand=self._get(row, col.get("brand", "")),
            wholesale_price=wholesale_price,
            msrp=msrp,
            case_pack=int(self._get(row, col.get("case_pack", "")) or "1"),
            category=self._get(row, col.get("category", "")),
            in_stock=in_stock,
            distributor_name=self.distributor_name,
        )

    @staticmethod
    def _get(row: dict, key: str) -> str:
        if not key:
            return ""
        return str(row.get(key, "")).strip()
