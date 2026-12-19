"""Phase 11 Real Market Data Engine — modular ingestion, versioning, and provenance tracking."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Protocol, Sequence

import numpy as np
import pandas as pd

from amie.data import OHLCValidationError, validate_bars

Timeframe = Literal["5m", "15m", "1h", "1d"]
DataSourceType = Literal["REAL_MARKET", "SYNTHETIC"]

TIMEFRAME_DELTAS: Dict[str, pd.Timedelta] = {
    "5m": pd.Timedelta(minutes=5),
    "15m": pd.Timedelta(minutes=15),
    "1h": pd.Timedelta(hours=1),
    "1d": pd.Timedelta(days=1),
}

DEFAULT_TIMEZONES: Dict[str, str] = {
    "NIFTY50": "Asia/Kolkata",
    "EURUSD": "UTC",
}


class DataProvenanceError(ValueError):
    """Raised when synthetic and real market datasets are improperly mixed."""


@dataclass(frozen=True)
class CorporateAction:
    """Split or dividend adjustment event applied before feature computation."""

    effective_date: str  # ISO date/timestamp
    action_type: Literal["SPLIT", "DIVIDEND"]
    factor: float  # Multiplicative price adjustment applied to bars strictly before effective_date


@dataclass(frozen=True)
class DatasetMetadata:
    """Immutable provenance & quality record for a versioned OHLCV dataset."""

    symbol: str
    timeframe: Timeframe
    source_name: str
    source_type: DataSourceType
    version: str
    checksum_sha256: str
    row_count: int
    first_timestamp: str
    last_timestamp: str
    timezone_normalized: str
    duplicate_count: int
    missing_candle_count: int
    missing_candle_samples: List[str]
    corporate_action_adjusted: bool
    ingested_at: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class HistoricalDataProvider(Protocol):
    """Protocol for modular historical market data providers."""

    source_name: str
    source_type: DataSourceType

    def fetch(self, symbol: str, timeframe: Timeframe) -> pd.DataFrame:
        """Load raw OHLCV data for a symbol and timeframe."""
        ...


def assert_no_synthetic_mix(existing_type: DataSourceType, incoming_type: DataSourceType) -> None:
    """Strictly forbid silently mixing REAL_MARKET and SYNTHETIC datasets."""
    if existing_type != incoming_type:
        raise DataProvenanceError(
            f"Refusing to mix data sources: existing={existing_type}, incoming={incoming_type}. "
            "Synthetic and real market data must remain strictly isolated."
        )


def compute_bars_checksum(df: pd.DataFrame) -> str:
    """Compute deterministic SHA-256 checksum over canonical OHLCV values."""
    canonical = df.loc[:, ["timestamp", "open", "high", "low", "close", "volume"]].copy()
    canonical["timestamp"] = canonical["timestamp"].astype(str)
    payload = canonical.to_json(orient="records", date_format="iso").encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def normalize_timezone(bars: pd.DataFrame, target_tz: str = "UTC") -> pd.DataFrame:
    """Ensure timestamps are timezone-aware and converted to target timezone (default UTC)."""
    df = validate_bars(bars)
    out = df.copy()
    out["timestamp"] = out["timestamp"].dt.tz_convert(target_tz)
    return out


def detect_missing_candles(
    bars: pd.DataFrame,
    timeframe: Timeframe,
    *,
    max_samples: int = 10,
) -> Dict[str, Any]:
    """Detect missing candle intervals relative to the expected timeframe cadence.

    Does NOT silently backfill or synthesize missing bars.
    For daily bars (`1d`), weekends are not counted as missing candles for equity/FX sanity.
    """
    if timeframe not in TIMEFRAME_DELTAS:
        raise ValueError(f"Unsupported timeframe {timeframe!r}. Supported: {list(TIMEFRAME_DELTAS)}")

    df = validate_bars(bars)
    step = TIMEFRAME_DELTAS[timeframe]
    timestamps = df["timestamp"].dt.tz_convert("UTC").reset_index(drop=True)
    missing: List[str] = []

    for i in range(1, len(timestamps)):
        prev_ts = timestamps.iloc[i - 1]
        curr_ts = timestamps.iloc[i]
        gap = curr_ts - prev_ts
        if gap <= step:
            continue
        cursor = prev_ts + step
        while cursor < curr_ts:
            # Skip Saturday (5) and Sunday (6) for daily bars to avoid false-positive market closure gaps
            if timeframe == "1d" and cursor.dayofweek >= 5:
                cursor += step
                continue
            missing.append(cursor.isoformat().replace("+00:00", "Z"))
            cursor += step

    return {
        "timeframe": timeframe,
        "missing_count": len(missing),
        "sample_missing": missing[:max_samples],
    }


def apply_corporate_action_adjustments(
    bars: pd.DataFrame,
    actions: Sequence[CorporateAction],
) -> pd.DataFrame:
    """Apply backward split/dividend adjustment factors strictly to historical bars.

    Prices before `effective_date` are multiplied by `factor`; volume is inversely adjusted on splits.
    """
    df = validate_bars(bars).copy()
    if not actions:
        return df

    for action in actions:
        if action.factor <= 0.0 or not np.isfinite(action.factor):
            raise ValueError(f"Invalid corporate action factor: {action.factor!r}")
        eff_ts = pd.Timestamp(action.effective_date)
        if eff_ts.tzinfo is None:
            eff_ts = eff_ts.tz_localize("UTC")
        else:
            eff_ts = eff_ts.tz_convert("UTC")

        mask = df["timestamp"] < eff_ts
        if not mask.any():
            continue
        for col in ("open", "high", "low", "close"):
            df.loc[mask, col] = df.loc[mask, col] * action.factor
        if action.action_type == "SPLIT":
            df.loc[mask, "volume"] = df.loc[mask, "volume"] / action.factor

    return validate_bars(df)


def ingest_market_data(
    bars: pd.DataFrame,
    *,
    symbol: str,
    timeframe: Timeframe,
    source_name: str,
    source_type: DataSourceType,
    corporate_actions: Optional[Sequence[CorporateAction]] = None,
    min_bars: int = 25,
) -> tuple[pd.DataFrame, DatasetMetadata]:
    """Validate, normalize, version, and profile an OHLCV dataset with full provenance."""
    if source_type not in ("REAL_MARKET", "SYNTHETIC"):
        raise ValueError(f"Invalid source_type: {source_type!r}")
    if timeframe not in TIMEFRAME_DELTAS:
        raise ValueError(f"Unsupported timeframe: {timeframe!r}")

    df = validate_bars(bars, min_bars=min_bars)
    adjusted = False
    if corporate_actions:
        df = apply_corporate_action_adjustments(df, corporate_actions)
        adjusted = True

    missing_info = detect_missing_candles(df, timeframe)
    checksum = compute_bars_checksum(df)
    version = f"{symbol.upper()}_{timeframe}_{source_type.lower()}_{checksum[:12]}"

    meta = DatasetMetadata(
        symbol=symbol.upper(),
        timeframe=timeframe,
        source_name=source_name,
        source_type=source_type,
        version=version,
        checksum_sha256=checksum,
        row_count=int(len(df)),
        first_timestamp=str(df["timestamp"].iloc[0]),
        last_timestamp=str(df["timestamp"].iloc[-1]),
        timezone_normalized="UTC",
        duplicate_count=0,  # validate_bars strictly rejects duplicates
        missing_candle_count=int(missing_info["missing_count"]),
        missing_candle_samples=list(missing_info["sample_missing"]),
        corporate_action_adjusted=adjusted,
        ingested_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    )
    return df, meta


class CSVHistoricalProvider:
    """CSV-backed historical data provider with explicit provenance sidecar detection."""

    def __init__(self, directory: str | Path, *, default_source_type: DataSourceType = "SYNTHETIC") -> None:
        self.directory = Path(directory)
        self.source_name = "csv_local"
        self.source_type = default_source_type

    def load_with_metadata(self, symbol: str, timeframe: Timeframe = "1d") -> tuple[pd.DataFrame, DatasetMetadata]:
        candidates = [
            self.directory / f"{symbol}_{timeframe}.csv",
            self.directory / f"{symbol}.csv",
        ]
        csv_path = next((p for p in candidates if p.exists()), None)
        if csv_path is None:
            raise FileNotFoundError(f"No CSV market data file found for {symbol} ({timeframe}) in {self.directory}")

        sidecar = csv_path.with_suffix(".meta.json")
        source_name = self.source_name
        source_type: DataSourceType = self.source_type
        if sidecar.exists():
            meta_raw = json.loads(sidecar.read_text(encoding="utf-8"))
            source_name = str(meta_raw.get("source_name", source_name))
            raw_type = str(meta_raw.get("source_type", source_type))
            if raw_type not in ("REAL_MARKET", "SYNTHETIC"):
                raise DataProvenanceError(f"Invalid source_type in {sidecar}: {raw_type!r}")
            source_type = raw_type  # type: ignore[assignment]

        raw = pd.read_csv(csv_path)
        return ingest_market_data(
            raw,
            symbol=symbol,
            timeframe=timeframe,
            source_name=source_name,
            source_type=source_type,
        )

    def fetch(self, symbol: str, timeframe: Timeframe) -> pd.DataFrame:
        df, _ = self.load_with_metadata(symbol, timeframe)
        return df
