"""Automated Cloud ETL Ingestion Worker for PostgreSQL/SQLite market bars & datasets.

Runnable via:
- CLI: `python -m app.services.ml_ingestion_worker --region ALL --force`
- Redis RQ / Celery Beat task: `run_scheduled_etl_task(...)`
- Cloud Scheduler / cron
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.entities import DatasetVersion, MarketBar, MarketDataset
from app.services.quant.engine_bridge import _ensure_quant_engine_on_path

_ensure_quant_engine_on_path()

from amie.data import MarketRegion  # noqa: E402
from amie.ingestion import is_post_market_close, run_region_ingestion  # noqa: E402
from amie.market_data import compute_bars_checksum  # noqa: E402


def run_etl_ingestion(
    db: Session,
    *,
    region: Optional[MarketRegion] = None,
    timeframe: str = "1d",
    lookback_bars: int = 360,
    symbols: Optional[Sequence[str]] = None,
    force: bool = False,
    user_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Fetch incremental OHLCV candles for INDIA/GLOBAL, validate, deduplicate, and persist to DB."""
    regions: List[MarketRegion] = [region] if region is not None else ["INDIA", "GLOBAL"]
    region_reports: List[Dict[str, Any]] = []

    for reg in regions:
        if not force and not is_post_market_close(reg):
            region_reports.append({"region": reg, "status": "SKIPPED_MARKET_OPEN", "bars_inserted": 0})
            continue

        # Determine latest stored timestamp per symbol for incremental fetch
        latest_rows = (
            db.query(MarketBar.symbol, func.max(MarketBar.timestamp))
            .filter(MarketBar.market_region == reg, MarketBar.timeframe == timeframe)
            .group_by(MarketBar.symbol)
            .all()
        )
        since_by_symbol = {
            sym: (ts.isoformat() if isinstance(ts, datetime) else str(ts))
            for sym, ts in latest_rows
            if ts is not None
        }

        result = run_region_ingestion(
            reg,
            timeframe=timeframe,
            lookback_bars=lookback_bars,
            symbols=symbols,
            since_by_symbol=since_by_symbol,
        )

        bars_inserted = 0
        symbols_updated: List[str] = []

        for batch in result.batches:
            existing_ts = {
                (r[0].replace(tzinfo=timezone.utc) if r[0].tzinfo is None else r[0].astimezone(timezone.utc))
                for r in db.query(MarketBar.timestamp)
                .filter(
                    MarketBar.market_region == batch.market_region,
                    MarketBar.symbol == batch.symbol,
                    MarketBar.timeframe == timeframe,
                    MarketBar.data_source == batch.data_source,
                )
                .all()
            }

            new_rows: List[MarketBar] = []
            for row in batch.bars.itertuples(index=False):
                ts = row.timestamp.to_pydatetime()
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=timezone.utc)
                else:
                    ts = ts.astimezone(timezone.utc)
                if ts in existing_ts:
                    continue
                new_rows.append(
                    MarketBar(
                        market_region=batch.market_region,
                        exchange=batch.exchange,
                        timezone=batch.timezone_name,
                        currency=batch.currency,
                        data_source=batch.data_source,
                        symbol=batch.symbol,
                        timeframe=timeframe,
                        timestamp=ts,
                        open=float(row.open),
                        high=float(row.high),
                        low=float(row.low),
                        close=float(row.close),
                        volume=float(row.volume),
                        provider_name=batch.provider_name,
                    )
                )

            if new_rows:
                db.add_all(new_rows)
                bars_inserted += len(new_rows)
                symbols_updated.append(batch.symbol)

            if user_id:
                ds = (
                    db.query(MarketDataset)
                    .filter(
                        MarketDataset.user_id == user_id,
                        MarketDataset.symbol == batch.symbol,
                        MarketDataset.timeframe == timeframe,
                        MarketDataset.source_type == batch.data_source,
                    )
                    .first()
                )
                if ds is None:
                    ds = MarketDataset(
                        user_id=user_id,
                        symbol=batch.symbol,
                        timeframe=timeframe,
                        source_name=batch.provider_name,
                        source_type=batch.data_source,
                        market_region=batch.market_region,
                        exchange=batch.exchange,
                        timezone=batch.timezone_name,
                        currency=batch.currency,
                        data_source=batch.data_source,
                    )
                    db.add(ds)
                    db.flush()

                checksum = compute_bars_checksum(batch.bars)
                if not db.query(DatasetVersion).filter(DatasetVersion.checksum_sha256 == checksum, DatasetVersion.user_id == user_id).first():
                    db.add(
                        DatasetVersion(
                            user_id=user_id,
                            dataset_id=ds.id,
                            version=f"{batch.symbol}_{timeframe}_{checksum[:12]}",
                            checksum_sha256=checksum,
                            source_type=batch.data_source,
                            row_count=int(len(batch.bars)),
                            first_timestamp=str(batch.bars["timestamp"].iloc[0]),
                            last_timestamp=str(batch.bars["timestamp"].iloc[-1]),
                            missing_candle_count=0,
                            corporate_action_adjusted=False,
                            metadata_json=json.dumps(
                                {
                                    "market_region": batch.market_region,
                                    "exchange": batch.exchange,
                                    "timezone": batch.timezone_name,
                                    "currency": batch.currency,
                                    "data_source": batch.data_source,
                                    "provider": batch.provider_name,
                                }
                            ),
                        )
                    )

        db.commit()
        region_reports.append(
            {
                "region": reg,
                "status": "COMPLETED",
                "bars_inserted": bars_inserted,
                "symbols_updated": symbols_updated,
                "skipped_symbols": result.skipped_symbols,
            }
        )

    return {
        "mode": "RESEARCH_ONLY",
        "executed_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "regions": region_reports,
    }


def run_scheduled_etl_task(region: Optional[str] = None, timeframe: str = "1d", force: bool = False) -> Dict[str, Any]:
    """RQ / Celery Beat / Cloud Scheduler entrypoint."""
    db = SessionLocal()
    try:
        reg: Optional[MarketRegion] = region if region in ("INDIA", "GLOBAL") else None  # type: ignore[assignment]
        return run_etl_ingestion(db, region=reg, timeframe=timeframe, force=force)
    finally:
        db.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="TradeKavach AI Backend ETL Ingestion Worker")
    parser.add_argument("--region", choices=["ALL", "INDIA", "GLOBAL"], default="ALL")
    parser.add_argument("--timeframe", choices=["5m", "15m", "1h", "1d"], default="1d")
    parser.add_argument("--lookback-bars", type=int, default=360)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    reg = None if args.region == "ALL" else args.region
    report = run_scheduled_etl_task(region=reg, timeframe=args.timeframe, force=args.force)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
