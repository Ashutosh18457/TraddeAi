"""Phase 9 Quantitative Intelligence Engine API routes (paper-only, non-advisory)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from app.services.quant.engine_bridge import (
    ModelName,
    ModelUnavailableError,
    OHLCValidationError,
    Symbol,
    bars_from_records,
    build_engine_config,
    evaluate_model,
    run_backtest,
    validate_ohlc_records,
)
from app.services.risk.atr_sizing import evaluate_atr_position_sizing
from app.services.risk.drawdown_breaker import evaluate_drawdown_circuit_breaker

router = APIRouter(prefix="/quant", tags=["Quantitative Intelligence (Paper Only)"])


class OHLCBarInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    timestamp: str
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0


class ValidateDataRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbol: Symbol
    bars: List[OHLCBarInput] = Field(min_length=1, max_length=10_000)


class QuantResearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbol: Symbol
    model: ModelName
    bars: List[OHLCBarInput] = Field(min_length=1, max_length=10_000)
    settings: Optional[Dict[str, Any]] = None


class PositionSizeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbol: str = "PORTFOLIO"
    atr_fraction: float
    risk_fraction: float = Field(default=0.005, gt=0.0, le=0.25)
    max_exposure: float = Field(default=1.0, gt=0.0, le=5.0)
    account_equity: Optional[float] = Field(default=None, gt=0.0)


class DrawdownCheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    peak_equity: float = Field(gt=0.0)
    current_equity: float = Field(ge=0.0)
    max_drawdown: float = Field(default=0.10, gt=0.0, lt=1.0)
    already_halted: bool = False


@router.get("/health")
def quant_health():
    return {
        "status": "ok",
        "module": "Phase 9 Quantitative Intelligence Engine",
        "mode": "paper",
        "live_trading_enabled": False,
        "supported_symbols": ["EURUSD", "NIFTY50"],
        "supported_models": ["random_forest", "xgboost"],
    }


@router.post("/validate-data")
def quant_validate_data(payload: ValidateDataRequest):
    try:
        result = validate_ohlc_records([b.model_dump() for b in payload.bars])
        return {"symbol": payload.symbol, **result}
    except OHLCValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"message": str(exc), "diagnostics": exc.diagnostics},
        ) from exc


@router.post("/position-size")
def quant_position_size(payload: PositionSizeRequest):
    try:
        equity = Decimal(str(payload.account_equity)) if payload.account_equity is not None else None
        return evaluate_atr_position_sizing(
            atr_fraction=payload.atr_fraction,
            risk_fraction=payload.risk_fraction,
            max_exposure=payload.max_exposure,
            account_equity=equity,
            symbol=payload.symbol,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.post("/drawdown-check")
def quant_drawdown_check(payload: DrawdownCheckRequest):
    peak = max(payload.peak_equity, payload.current_equity) if not payload.already_halted else payload.peak_equity
    threshold = peak * (1.0 - payload.max_drawdown)
    dd_fraction = max(0.0, 1.0 - (payload.current_equity / peak)) if peak > 0 else 0.0
    halted = payload.already_halted or (payload.current_equity <= threshold)
    return {
        "status": "BREACHED" if halted else ("WARNING" if dd_fraction >= payload.max_drawdown * 0.8 else "SAFE"),
        "halted": halted,
        "requires_explicit_reset": halted,
        "peak_equity": round(peak, 4),
        "current_equity": round(payload.current_equity, 4),
        "drawdown_fraction": round(dd_fraction, 6),
        "max_drawdown_threshold": payload.max_drawdown,
        "trigger_equity_level": round(threshold, 4),
    }


@router.post("/evaluate")
def quant_evaluate(payload: QuantResearchRequest):
    try:
        cfg = build_engine_config(payload.settings)
        df = bars_from_records([b.model_dump() for b in payload.bars])
        return evaluate_model(df, payload.symbol, payload.model, cfg)
    except OHLCValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"message": str(exc), "diagnostics": exc.diagnostics},
        ) from exc
    except ModelUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.post("/backtest")
def quant_backtest(payload: QuantResearchRequest):
    try:
        cfg = build_engine_config(payload.settings)
        df = bars_from_records([b.model_dump() for b in payload.bars])
        return run_backtest(df, payload.symbol, payload.model, cfg)
    except OHLCValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"message": str(exc), "diagnostics": exc.diagnostics},
        ) from exc
    except ModelUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
