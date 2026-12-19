"""Pluggable MarketDataProvider interface and regional feed adapters (env-configured, zero hardcoded secrets)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Optional, Protocol

import pandas as pd

from amie.data.core import OHLCValidationError, generate_synthetic_ohlc, validate_bars
from amie.data.universe import MarketRegion, UniverseSymbolConfig, categorize_symbol


@dataclass(frozen=True)
class FetchedMarketBatch:
    """Validated OHLCV batch tagged with strict regional & provenance metadata."""

    bars: pd.DataFrame
    symbol: str
    market_region: MarketRegion
    exchange: str
    timezone_name: str
    currency: str
    data_source: str  # REAL_MARKET | SYNTHETIC
    provider_name: str
    fetched_at: str


class MarketDataProvider(Protocol):
    """Pluggable market data provider contract for automated ETL ingestion."""

    provider_name: str
    market_region: MarketRegion

    def fetch_ohlcv(
        self,
        symbol: str,
        *,
        timeframe: str = "1d",
        lookback_bars: int = 360,
        since: Optional[str] = None,
    ) -> FetchedMarketBatch:
        """Fetch, normalize to UTC, and strictly validate OHLCV bars."""
        ...


class _BaseFeedAdapter:
    """Shared local/API feed resolution with strict OHLC validation and graceful fallback."""

    provider_name: str = "base_feed"
    market_region: MarketRegion = "GLOBAL"
    api_key_env: str = ""
    api_url_env: str = ""

    def __init__(
        self,
        *,
        data_dirs: Optional[list[Path]] = None,
        allow_synthetic_fallback: bool = True,
    ) -> None:
        engine_root = Path(__file__).resolve().parents[3]
        self.data_dirs = data_dirs or [
            engine_root / "data",
            engine_root / "data" / "normalized",
        ]
        self.allow_synthetic_fallback = allow_synthetic_fallback

    def _has_live_credentials(self) -> bool:
        key = os.getenv(self.api_key_env, "").strip() if self.api_key_env else ""
        url = os.getenv(self.api_url_env, "").strip() if self.api_url_env else ""
        return bool(key and url)

    def _load_local_csv(self, symbol: str) -> Optional[pd.DataFrame]:
        sym = symbol.strip().upper()
        for directory in self.data_dirs:
            candidate = directory / f"{sym}.csv"
            if candidate.exists():
                raw = pd.read_csv(candidate)
                return validate_bars(raw)
        return None

    def _filter_since(self, df: pd.DataFrame, since: Optional[str]) -> pd.DataFrame:
        if not since:
            return df
        cutoff = pd.Timestamp(since)
        if cutoff.tzinfo is None:
            cutoff = cutoff.tz_localize("UTC")
        else:
            cutoff = cutoff.tz_convert("UTC")
        filtered = df[df["timestamp"] > cutoff].reset_index(drop=True)
        return filtered

    def fetch_ohlcv(
        self,
        symbol: str,
        *,
        timeframe: str = "1d",
        lookback_bars: int = 360,
        since: Optional[str] = None,
    ) -> FetchedMarketBatch:
        meta: UniverseSymbolConfig = categorize_symbol(symbol)
        if meta.market_region != self.market_region:
            raise ValueError(
                f"Region isolation error: provider '{self.provider_name}' handles '{self.market_region}', "
                f"not '{meta.market_region}' (symbol={symbol})."
            )

        data_source = "REAL_MARKET"
        provider_used = self.provider_name

        # 1. Live API adapter stub (ready for external REST/WebSocket feed via .env)
        df: Optional[pd.DataFrame] = None
        if self._has_live_credentials():
            df = self._fetch_from_remote_api(meta, timeframe=timeframe, lookback_bars=lookback_bars, since=since)

        # 2. Local curated/normalized CSV feed fallback
        if df is None:
            local_df = self._load_local_csv(meta.symbol)
            if local_df is not None:
                df = local_df
                meta_file = next((d / f"{meta.symbol}.meta.json" for d in self.data_dirs if (d / f"{meta.symbol}.meta.json").exists()), None)
                if meta_file is not None:
                    import json
                    info = json.loads(meta_file.read_text(encoding="utf-8"))
                    data_source = str(info.get("source_type", "REAL_MARKET"))
                provider_used = f"{self.provider_name}:local_csv"

        # 3. Graceful synthetic fallback (strictly tagged SYNTHETIC — never masquerades as REAL_MARKET)
        if df is None:
            if not self.allow_synthetic_fallback:
                raise OHLCValidationError(
                    f"No live credentials ({self.api_key_env}/{self.api_url_env}) or local CSV found for {meta.symbol}."
                )
            df = generate_synthetic_ohlc(meta.symbol, bars=max(lookback_bars, 25))
            data_source = "SYNTHETIC"
            provider_used = f"{self.provider_name}:synthetic_fallback"

        df = validate_bars(df)
        if lookback_bars > 0 and len(df) > lookback_bars:
            df = df.iloc[-lookback_bars:].reset_index(drop=True)
        if since:
            df = self._filter_since(df, since)

        return FetchedMarketBatch(
            bars=df,
            symbol=meta.symbol,
            market_region=meta.market_region,
            exchange=meta.exchange,
            timezone_name=meta.timezone_label,
            currency=meta.currency,
            data_source=data_source,
            provider_name=provider_used,
            fetched_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        )

    def _fetch_from_remote_api(
        self,
        meta: UniverseSymbolConfig,
        *,
        timeframe: str,
        lookback_bars: int,
        since: Optional[str],
    ) -> Optional[pd.DataFrame]:
        """Override in regional adapters to call external market data APIs using env credentials."""
        return None


class IndiaMarketFeedAdapter(_BaseFeedAdapter):
    """Indian market feed adapter (NSE/BSE, IST -> UTC normalized)."""

    provider_name = "india_market_feed"
    market_region: MarketRegion = "INDIA"
    api_key_env = "INDIA_MARKET_API_KEY"
    api_url_env = "INDIA_MARKET_API_URL"


class GlobalMarketFeedAdapter(_BaseFeedAdapter):
    """Global & Forex market feed adapter (NYSE/NASDAQ/FOREX, EST/UTC -> UTC normalized)."""

    provider_name = "global_market_feed"
    market_region: MarketRegion = "GLOBAL"
    api_key_env = "GLOBAL_MARKET_API_KEY"
    api_url_env = "GLOBAL_MARKET_API_URL"


def get_provider_for_region(
    region: MarketRegion,
    *,
    data_dirs: Optional[list[Path]] = None,
    allow_synthetic_fallback: bool = True,
) -> _BaseFeedAdapter:
    """Factory returning the isolated feed adapter for `INDIA` or `GLOBAL`."""
    if region == "INDIA":
        return IndiaMarketFeedAdapter(data_dirs=data_dirs, allow_synthetic_fallback=allow_synthetic_fallback)
    if region == "GLOBAL":
        return GlobalMarketFeedAdapter(data_dirs=data_dirs, allow_synthetic_fallback=allow_synthetic_fallback)
    raise ValueError(f"Unsupported market_region: {region!r}")
