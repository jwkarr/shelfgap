"""Checks if a product exists in loaded distributor catalogs."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from shelfgap.models.distributor import DistributorProduct
from shelfgap.models.product import Product

logger = logging.getLogger(__name__)


@dataclass
class DistributorEnricher:
    """Maintains an in-memory UPC→DistributorProduct index for fast lookups."""

    _index: dict[str, DistributorProduct] = field(default_factory=dict)

    def load_catalog(self, products: list[DistributorProduct]) -> None:
        """Index a distributor catalog by UPC. Last write wins if duplicates."""
        for p in products:
            if p.upc and p.in_stock:
                self._index[p.upc] = p
        logger.info("Distributor index now has %d UPCs", len(self._index))

    def lookup(self, upc: str) -> DistributorProduct | None:
        """Check if a UPC exists in any loaded distributor catalog."""
        return self._index.get(upc)

    def enrich(self, product: Product) -> tuple[Product, DistributorProduct | None]:
        """Check if the product is available from a distributor."""
        dist = self.lookup(product.upc)
        return product, dist
