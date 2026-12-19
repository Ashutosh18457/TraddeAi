"""Personal Trader Mode API — Simplicity-First layer powered directly by AMIE TradeKavachEngine."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from amie.data import OHLCValidationError
from amie.market_data import CSVHistoricalProvider, DataProvenanceError
from amie.sdk import TradeKavachEngine

router = APIRouter(prefix="/intelligence", tags=["Personal Trader Mode (Analysis Only)"])

SUPPORTED_INSTRUMENTS: Dict[str, Dict[str, str]] = {
    "NIFTY50": {
        "symbol": "NIFTY50",
        "name": "NIFTY 50 Index",
        "market": "Indian Index",
        "timeframe": "1d",
    },
    "EURUSD": {
        "symbol": "EURUSD",
        "name": "EUR / USD",
        "market": "Forex",
        "timeframe": "1d",
    },
}


def _data_dir() -> Path:
    return Path(__file__).resolve().parents[4] / "quant-engine" / "data"


class AnalyseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbol: str = Field(min_length=2, max_length=24)


@router.get("/instruments")
def list_instruments() -> Dict[str, Any]:
    """List supported markets and instruments with honest data-source availability."""
    data_dir = _data_dir()
    items: List[Dict[str, Any]] = []
    for sym, info in SUPPORTED_INSTRUMENTS.items():
        csv_path = data_dir / f"{sym}.csv"
        meta_path = data_dir / f"{sym}.meta.json"
        source_type = "REAL_MARKET" if meta_path.exists() else ("SYNTHETIC" if csv_path.exists() else "UNAVAILABLE")
        items.append({**info, "data_available": csv_path.exists(), "data_source_type": source_type})
    return {
        "mode": "analysis_only",
        "live_orders_enabled": False,
        "instruments": items,
    }


@router.post("/analyse")
def analyse_instrument(payload: AnalyseRequest) -> Dict[str, Any]:
    """One-call automated market intelligence powered directly by TradeKavachEngine."""
    symbol = payload.symbol.strip().upper()
    if symbol not in SUPPORTED_INSTRUMENTS:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Instrument '{symbol}' is not supported. Supported: {list(SUPPORTED_INSTRUMENTS.keys())}.",
        )

    info = SUPPORTED_INSTRUMENTS[symbol]
    data_dir = _data_dir()
    provider = CSVHistoricalProvider(data_dir, default_source_type="SYNTHETIC")

    try:
        df, meta = provider.load_with_metadata(symbol, timeframe="1d")
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Market data file for '{symbol}' is unavailable. No mock data substituted.",
        ) from exc
    except (OHLCValidationError, DataProvenanceError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Market data validation failed for '{symbol}': {exc}",
        ) from exc

    try:
        engine = TradeKavachEngine(mode="paper")
        intel = engine.analyze(
            df,
            symbol=symbol,
            horizon="Next 1-2 Bars (Daily)",
            source_type=meta.source_type,
            probability_up=None,       # Never fabricate unvalidated probability
            is_calibrated=False,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Quantitative engine analysis failed safely.",
        ) from exc

    supporting_factors = [f for f in intel["important_factors"] if "elevated" not in f.lower() and "synthetic" not in f.lower()]
    risk_factors = []
    if intel["risk_level"] == "HIGH":
        risk_factors.append("Volatility is high — price swings can be larger than usual.")
    elif intel["risk_level"] == "MEDIUM":
        risk_factors.append("Moderate volatility — manage position size carefully.")
    else:
        risk_factors.append("Volatility is currently low relative to history.")

    if meta.missing_candle_count > 0:
        risk_factors.append(f"Dataset has {meta.missing_candle_count} missing candle gap(s).")
    if meta.source_type != "REAL_MARKET":
        risk_factors.append("Live market data is not connected — this analysis uses local synthetic research data.")

    return {
        "symbol": symbol,
        "name": info["name"],
        "market": info["market"],
        "mode": "analysis_only",
        "live_orders_enabled": False,
        "market_outlook": intel["market_outlook"],
        "bullish_probability": intel["direction_probability"],
        "bearish_probability": (
            round(1.0 - intel["direction_probability"], 4) if intel["direction_probability"] is not None else None
        ),
        "probability_status": (
            "CALIBRATED_MODEL"
            if intel["direction_probability"] is not None
            else "NOT_SHOWN (No real-market validated probability model connected)"
        ),
        "expected_movement_range": intel["expected_movement_range"],
        "volatility": intel["volatility"],
        "risk_level": intel["risk_level"],
        "market_trend": intel["market_trend"],
        "market_regime": intel["market_regime"],
        "prediction_horizon": intel["prediction_horizon"],
        "supporting_factors": supporting_factors or ["No strong directional factor detected."],
        "risk_factors": risk_factors,
        "model_validation_status": "RESEARCH_ONLY" if meta.source_type != "REAL_MARKET" else "VALIDATED",
        "data_source_type": meta.source_type,
        "data_freshness": intel["data_freshness"],
        "data_quality": intel["data_quality"],
        "data_timestamp": intel["data_timestamp"],
        "note": (
            "Analysis-only mode. Model confidence is NOT the probability of a profitable trade. "
            "No real orders are placed and no profits are guaranteed."
        ),
    }
