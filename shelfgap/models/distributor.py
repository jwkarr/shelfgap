"""Distributor catalog product model."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(kw_only=True)
class DistributorProduct:
    """A product from a distributor/wholesale catalog."""

    upc: str
    sku: str = ""
    title: str
    brand: str = ""
    wholesale_price: float
    msrp: float | None = None
    case_pack: int = 1
    minimum_order: int = 1
    delivery_cost: float = 0.0
    distributor_name: str
    category: str = ""
    in_stock: bool = True
    last_updated: datetime | None = None
