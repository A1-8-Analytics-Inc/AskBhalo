from __future__ import annotations

from abc import ABC, abstractmethod

import polars as pl

from data_platform.ingestion.base.types import (
    AdapterMetadata,
    FetchRequest,
    FetchResult,
    SourceValidationResult,
)


class SourceAdapter(ABC):
    """Reusable source-adapter contract.

    Implementations must not leak publisher-specific assumptions into this base class.
    Future adapters (OEB, CER, NRCan, Statistics Canada, CMHC, CanadaBuys, Ontario
    Open Data) should implement this interface independently.
    """

    @abstractmethod
    def get_metadata(self) -> AdapterMetadata: ...

    @abstractmethod
    def discover(self) -> dict: ...

    @abstractmethod
    def fetch(self, request: FetchRequest) -> FetchResult: ...

    @abstractmethod
    def validate_source(self, payload: bytes) -> SourceValidationResult: ...

    @abstractmethod
    def parse(self, payload: bytes) -> pl.DataFrame: ...

    @abstractmethod
    def standardize(self, parsed: pl.DataFrame) -> pl.DataFrame: ...
