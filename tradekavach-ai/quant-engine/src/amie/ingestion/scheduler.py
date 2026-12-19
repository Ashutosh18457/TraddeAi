"""Automated cloud/cron ETL ingestion scheduler for INDIA and GLOBAL markets."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from datetime import datetime, time, timezone
from pathlib import Path
from typing import Dict, List, Optional, Sequence
from zoneinfo import ZoneInfo

import pandas as pd

from amie.data import (
    FetchedMarketBatch,
    MarketRegion,
    get_provider_for_region,
    list_universe_symbols,
    validate_bars,
)


@dataclass(frozen=True)
class IngestionRunResult:
    region: MarketRegion
    timeframe: str
    batches: List[FetchedMarketBatch]
    skipped_symbols: Dict[str, str]
    executed_at: str

    def to_summary(self) -> Dict[str, object]:
        return {
            "region": self.region,
            "timeframe": self.timeframe,
            "executed_at": self.executed_at,
            "ingested_symbols": [
                {
                    "symbol": b.symbol,
                    "exchange": b.exchange,
                    "timezone": b.timezone_name,
                    "currency": b.currency,
                    "data_source": b.data_source,
                    "provider": b.provider_name,
                    "rows": int(len(b.bars)),
                    "first_timestamp": str(b.bars["timestamp"].iloc[0]) if len(b.bars) else None,
                    "last_timestamp": str(b.bars["timestamp"].iloc[-1]) if len(b.bars) else None,
                }
                for b in self.batches
            ],
            "skipped_symbols": self.skipped_symbols,
        }


def is_post_market_close(region: MarketRegion, now_utc: Optional[datetime] = None) -> bool:
    """Return True if the regional market has completed its daily close."""
    now = now_utc or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    else:
        now = now.astimezone(timezone.utc)

    if region == "INDIA":
        ist_now = now.astimezone(ZoneInfo("Asia/Kolkata"))
        return ist_now.time() >= time(15, 30)
    if region == "GLOBAL":
        est_now = now.astimezone(ZoneInfo("America/New_York"))
        return est_now.time() >= time(16, 0) or now.time() >= time(21, 0)
    raise ValueError(f"Unsupported region: {region!r}")


def run_region_ingestion(
    region: MarketRegion,
    *,
    timeframe: str = "1d",
    lookback_bars: int = 360,
    symbols: Optional[Sequence[str]] = None,
    since_by_symbol: Optional[Dict[str, str]] = None,
    data_dirs: Optional[List[Path]] = None,
    allow_synthetic_fallback: bool = True,
) -> IngestionRunResult:
    """Fetch, validate, and deduplicate OHLCV bars for all configured symbols in a region."""
    provider = get_provider_for_region(
        region,
        data_dirs=data_dirs,
        allow_synthetic_fallback=allow_synthetic_fallback,
    )
    target_symbols = (
        [s.strip().upper() for s in symbols]
        if symbols is not None
        else [u.symbol for u in list_universe_symbols(region)]
    )

    batches: List[FetchedMarketBatch] = []
    skipped: Dict[str, str] = {}

    for sym in target_symbols:
        since = (since_by_symbol or {}).get(sym)
        try:
            batch = provider.fetch_ohlcv(
                sym,
                timeframe=timeframe,
                lookback_bars=lookback_bars,
                since=since,
            )
            if len(batch.bars) == 0:
                skipped[sym] = "No new incremental bars after cutoff."
                continue
            # Ensure strict validation & deduplication when full window is present
            if len(batch.bars) >= 25:
                deduped = batch.bars.drop_duplicates(subset=["timestamp"]).sort_values("timestamp").reset_index(drop=True)
                validated = validate_bars(deduped)
                batch = FetchedMarketBatch(
                    bars=validated,
                    symbol=batch.symbol,
                    market_region=batch.market_region,
                    exchange=batch.exchange,
                    timezone_name=batch.timezone_name,
                    currency=batch.currency,
                    data_source=batch.data_source,
                    provider_name=batch.provider_name,
                    fetched_at=batch.fetched_at,
                )
            batches.append(batch)
        except Exception as exc:
            skipped[sym] = str(exc)

    return IngestionRunResult(
        region=region,
        timeframe=timeframe,
        batches=batches,
        skipped_symbols=skipped,
        executed_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    )


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="TradeKavach AI Automated Multi-Market ETL Scheduler")
    parser.add_argument("--region", choices=["ALL", "INDIA", "GLOBAL"], default="ALL")
    parser.add_argument("--timeframe", choices=["5m", "15m", "1h", "1d"], default="1d")
    parser.add_argument("--lookback-bars", type=int, default=360)
    parser.add_argument("--force", action="store_true", help="Ignore post-market-close window check.")
    args = parser.parse_args(argv)

    regions: List[MarketRegion] = ["INDIA", "GLOBAL"] if args.region == "ALL" else [args.region]  # type: ignore[list-item]
    summaries = []
    for reg in regions:
        if not args.force and not is_post_market_close(reg):
            summaries.append({"region": reg, "status": "SKIPPED_MARKET_OPEN"})
            continue
        res = run_region_ingestion(reg, timeframe=args.timeframe, lookback_bars=args.lookback_bars)
        summaries.append(res.to_summary())

    print(json.dumps({"paper_only": True, "runs": summaries}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
