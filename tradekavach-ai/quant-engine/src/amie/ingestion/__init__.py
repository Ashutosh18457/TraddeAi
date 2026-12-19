"""Automated multi-market ETL ingestion and scheduling."""

from amie.ingestion.scheduler import (
    IngestionRunResult,
    is_post_market_close,
    run_region_ingestion,
)

__all__ = [
    "IngestionRunResult",
    "is_post_market_close",
    "run_region_ingestion",
]
