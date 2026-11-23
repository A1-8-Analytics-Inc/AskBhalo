from __future__ import annotations

from data_platform.ingestion.sources.oeb.catalog_parser import (
    HOMEPAGE,
    INVENTORY_URL,
    DiscoveredOEBDataset,
    parse_oeb_detail,
    parse_oeb_inventory,
)
from data_platform.ingestion.sources.oeb.catalog_service import OEBCatalogDiscoveryAdapter, persist_oeb_catalog

__all__ = [
    "HOMEPAGE",
    "INVENTORY_URL",
    "DiscoveredOEBDataset",
    "OEBCatalogDiscoveryAdapter",
    "parse_oeb_detail",
    "parse_oeb_inventory",
    "persist_oeb_catalog",
]
