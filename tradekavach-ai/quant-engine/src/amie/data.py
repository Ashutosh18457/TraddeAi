"""Strict OHLC BarSource protocol, CSV loader, validator, and synthetic fixtures."""

from __future__ import annotations

from pathlib import Path
from typing import Any, List, Protocol, Sequence, Tuple

import numpy as np
import pandas as pd

REQUIRED_COLUMNS: Tuple[str, ...] = ("timestamp", "open", "high", "low", "close", "volume")
PRICE_COLUMNS: Tuple[str, ...] = ("open", "high", "low", "close")
MIN_VALIDATION_BARS = 25


class OHLCValidationError(ValueError):
    """Raised when OHLC bar data violates the strict BarSource contract."""

    def __init__(self, message: str, diagnostics: List[str] | None = None) -> None:
        self.diagnostics = diagnostics or []
        full = message
        if self.diagnostics:
            full = f"{message} | Details: {'; '.join(self.diagnostics)}"
        super().__init__(full)


class BarSource(Protocol):
    """Standardized protocol for OHLC data providers."""

    def load(self, symbol: str) -> pd.DataFrame:
        """Load and validate completed OHLC bars for a symbol."""
        ...


def _check_timezone_aware(raw_timestamps: pd.Series) -> pd.Series:
    """Parse timestamps strictly ensuring every value carries explicit timezone info."""
    if raw_timestamps.isna().any():
        bad_idx = raw_timestamps[raw_timestamps.isna()].index.tolist()[:5]
        raise OHLCValidationError(
            "Missing timestamp values detected.",
            diagnostics=[f"rows_with_null_timestamp={bad_idx}"],
        )

    # Check already-datetime Series
    if isinstance(raw_timestamps.dtype, pd.DatetimeTZDtype):
        return raw_timestamps.dt.tz_convert("UTC")
    if pd.api.types.is_datetime64_ns_dtype(raw_timestamps.dtype):
        raise OHLCValidationError(
            "Timestamps are missing timezone information (naive datetime64).",
            diagnostics=["Every timestamp must include explicit UTC offset or 'Z' suffix."],
        )

    parsed_values = []
    missing_tz_rows: List[int] = []
    unparseable_rows: List[Tuple[int, Any]] = []
    for idx, val in raw_timestamps.items():
        try:
            ts = pd.Timestamp(val)
        except Exception:
            unparseable_rows.append((int(idx), val))
            continue
        if pd.isna(ts):
            unparseable_rows.append((int(idx), val))
            continue
        if ts.tzinfo is None:
            missing_tz_rows.append(int(idx))
            continue
        parsed_values.append(ts.tz_convert("UTC"))

    if unparseable_rows:
        raise OHLCValidationError(
            "Unparseable timestamp values detected.",
            diagnostics=[f"invalid_timestamps={unparseable_rows[:5]}"],
        )
    if missing_tz_rows:
        raise OHLCValidationError(
            "Timestamps are missing timezone information.",
            diagnostics=[
                f"naive_timestamp_rows={missing_tz_rows[:10]}",
                "Expected ISO-8601 strings with explicit timezone (e.g. '2025-01-01T00:00:00Z' or '+05:30').",
            ],
        )

    return pd.Series(parsed_values, index=raw_timestamps.index, dtype="datetime64[ns, UTC]")


def validate_bars(bars: pd.DataFrame, *, min_bars: int = MIN_VALIDATION_BARS) -> pd.DataFrame:
    """Strictly validate completed OHLC bars without silently sorting, repairing, or backfilling.

    Rejects:
    - Missing required columns or insufficient bars
    - Missing timezone information
    - Duplicate timestamps
    - Non-monotonic timestamps
    - NaN and infinite values
    - Negative or zero invalid prices (and negative volume)
    - High below Open or Close
    - Low above Open or Close
    - High below Low
    """
    if not isinstance(bars, pd.DataFrame):
        raise OHLCValidationError("Input bars must be a pandas DataFrame.")

    missing_cols = [col for col in REQUIRED_COLUMNS if col not in bars.columns]
    if missing_cols:
        raise OHLCValidationError(
            "Missing required OHLC columns.",
            diagnostics=[f"missing={missing_cols}", f"required={list(REQUIRED_COLUMNS)}"],
        )

    if len(bars) < min_bars:
        raise OHLCValidationError(
            f"Insufficient OHLC bars: received {len(bars)}, minimum required is {min_bars}.",
            diagnostics=[f"row_count={len(bars)}", f"min_bars={min_bars}"],
        )

    df = bars.loc[:, list(REQUIRED_COLUMNS)].copy().reset_index(drop=True)

    # 1. Timezone-aware timestamps
    utc_timestamps = _check_timezone_aware(df["timestamp"])

    # 2. Duplicate timestamps (do NOT deduplicate)
    dup_mask = utc_timestamps.duplicated(keep=False)
    if dup_mask.any():
        dup_rows = df.index[dup_mask].tolist()[:10]
        dup_vals = utc_timestamps[dup_mask].astype(str).tolist()[:5]
        raise OHLCValidationError(
            "Duplicate timestamps detected.",
            diagnostics=[f"duplicate_rows={dup_rows}", f"sample_values={dup_vals}"],
        )

    # 3. Strictly increasing monotonic timestamps (do NOT sort)
    if not utc_timestamps.is_monotonic_increasing:
        deltas = utc_timestamps.diff()
        bad_rows = deltas[deltas <= pd.Timedelta(0)].index.tolist()[:10]
        raise OHLCValidationError(
            "Timestamps are not strictly monotonically increasing (no silent sorting allowed).",
            diagnostics=[f"non_monotonic_rows={bad_rows}"],
        )

    df["timestamp"] = utc_timestamps

    # 4. Numeric coercion checks without silently filling NaNs
    for col in (*PRICE_COLUMNS, "volume"):
        numeric = pd.to_numeric(df[col], errors="coerce")
        if numeric.isna().any():
            bad_rows = numeric[numeric.isna()].index.tolist()[:10]
            raise OHLCValidationError(
                f"NaN or non-numeric values detected in column '{col}'.",
                diagnostics=[f"column={col}", f"bad_rows={bad_rows}"],
            )
        if not np.isfinite(numeric.to_numpy(dtype=float)).all():
            bad_rows = df.index[~np.isfinite(numeric.to_numpy(dtype=float))].tolist()[:10]
            raise OHLCValidationError(
                f"Infinite values detected in column '{col}'.",
                diagnostics=[f"column={col}", f"bad_rows={bad_rows}"],
            )
        df[col] = numeric.astype(float)

    # 5. Positive prices & non-negative volume
    for col in PRICE_COLUMNS:
        bad_mask = df[col] <= 0.0
        if bad_mask.any():
            bad_rows = df.index[bad_mask].tolist()[:10]
            raise OHLCValidationError(
                f"Negative or zero prices detected in column '{col}'.",
                diagnostics=[f"column={col}", f"bad_rows={bad_rows}"],
            )

    neg_vol = df["volume"] < 0.0
    if neg_vol.any():
        bad_rows = df.index[neg_vol].tolist()[:10]
        raise OHLCValidationError(
            "Negative volume detected.",
            diagnostics=[f"bad_rows={bad_rows}"],
        )

    # 6. OHLC structural bounds
    high_below_low = df["high"] < df["low"]
    if high_below_low.any():
        bad_rows = df.index[high_below_low].tolist()[:10]
        raise OHLCValidationError(
            "High price is below Low price.",
            diagnostics=[f"bad_rows={bad_rows}"],
        )

    high_below_oc = (df["high"] < df["open"]) | (df["high"] < df["close"])
    if high_below_oc.any():
        bad_rows = df.index[high_below_oc].tolist()[:10]
        raise OHLCValidationError(
            "High price is below Open or Close price.",
            diagnostics=[f"bad_rows={bad_rows}"],
        )

    low_above_oc = (df["low"] > df["open"]) | (df["low"] > df["close"])
    if low_above_oc.any():
        bad_rows = df.index[low_above_oc].tolist()[:10]
        raise OHLCValidationError(
            "Low price is above Open or Close price.",
            diagnostics=[f"bad_rows={bad_rows}"],
        )

    return df


def bars_from_records(records: Sequence[dict[str, Any]], *, min_bars: int = MIN_VALIDATION_BARS) -> pd.DataFrame:
    """Convert JSON-like bar records to a strictly validated DataFrame."""
    df = pd.DataFrame.from_records(list(records))
    return validate_bars(df, min_bars=min_bars)


class CSVBarSource:
    """CSV-backed implementation of the BarSource protocol."""

    def __init__(self, directory: str | Path) -> None:
        self.directory = Path(directory)

    def load(self, symbol: str) -> pd.DataFrame:
        path = self.directory / f"{symbol}.csv"
        if not path.exists():
            raise FileNotFoundError(f"OHLC CSV file not found for symbol '{symbol}': {path}")
        raw = pd.read_csv(path)
        return validate_bars(raw)


def generate_synthetic_ohlc(
    symbol: str,
    *,
    bars: int = 360,
    seed: int = 42,
    start_iso: str = "2025-01-01T00:00:00Z",
) -> pd.DataFrame:
    """Generate clearly synthetic OHLC pipeline fixtures (NOT real market history)."""
    rng = np.random.default_rng(seed + (101 if symbol == "NIFTY50" else 7))
    if symbol == "EURUSD":
        price = 1.0800
        vol = 0.0045
        decimals = 5
    elif symbol == "NIFTY50":
        price = 24000.0
        vol = 0.0085
        decimals = 2
    else:
        raise ValueError(f"Unsupported symbol for synthetic fixture: {symbol}")

    timestamps = pd.date_range(start=start_iso, periods=bars, freq="D", tz="UTC")
    rows = []
    drift = 0.0
    for ts in timestamps:
        # Mild mean-reverting + regime drift so both UP/DOWN classes appear reliably
        drift = 0.65 * drift + rng.normal(0.0, vol * 0.35)
        open_p = price * (1.0 + rng.normal(0.0, vol * 0.15))
        ret = drift + rng.normal(0.0, vol)
        close_p = open_p * (1.0 + ret)
        wick_up = abs(rng.normal(0.0, vol * 0.6))
        wick_dn = abs(rng.normal(0.0, vol * 0.6))
        high_p = max(open_p, close_p) * (1.0 + wick_up)
        low_p = min(open_p, close_p) * (1.0 - wick_dn)
        low_p = max(low_p, 1e-6)
        rows.append(
            {
                "timestamp": ts.isoformat().replace("+00:00", "Z"),
                "open": round(float(open_p), decimals),
                "high": round(float(high_p), decimals),
                "low": round(float(low_p), decimals),
                "close": round(float(close_p), decimals),
                "volume": 0.0 if symbol == "EURUSD" else float(round(rng.uniform(1e5, 5e5), 0)),
            }
        )
        price = close_p

    return validate_bars(pd.DataFrame(rows))
