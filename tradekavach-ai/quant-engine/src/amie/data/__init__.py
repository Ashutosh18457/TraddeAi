"""Multi-market OHLCV validation, universe categorization, and pluggable providers."""

from amie.data.core import (
    MIN_VALIDATION_BARS,
    PRICE_COLUMNS,
    REQUIRED_COLUMNS,
    BarSource,
    CSVBarSource,
    OHLCValidationError,
    bars_from_records,
    generate_synthetic_ohlc,
    validate_bars,
)
from amie.data.providers import (
    FetchedMarketBatch,
    GlobalMarketFeedAdapter,
    IndiaMarketFeedAdapter,
    MarketDataProvider,
    get_provider_for_region,
)
from amie.data.universe import (
    CurrencyCode,
    ExchangeName,
    MarketRegion,
    UniverseSymbolConfig,
    categorize_symbol,
    list_universe_symbols,
    load_universe,
)

__all__ = [
    "BarSource",
    "CSVBarSource",
    "CurrencyCode",
    "ExchangeName",
    "FetchedMarketBatch",
    "GlobalMarketFeedAdapter",
    "IndiaMarketFeedAdapter",
    "MIN_VALIDATION_BARS",
    "MarketDataProvider",
    "MarketRegion",
    "OHLCValidationError",
    "PRICE_COLUMNS",
    "REQUIRED_COLUMNS",
    "UniverseSymbolConfig",
    "bars_from_records",
    "categorize_symbol",
    "generate_synthetic_ohlc",
    "get_provider_for_region",
    "list_universe_symbols",
    "load_universe",
    "validate_bars",
]
