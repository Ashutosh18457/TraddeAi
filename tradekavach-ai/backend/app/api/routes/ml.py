"""Phase 11 Authenticated ML Prediction Engine API routes (paper-only, user-isolated)."""

from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Literal, Optional

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import (
    DatasetVersion,
    MarketBar,
    MarketDataset,
    MLModelVersion,
    MLPerformanceMetric,
    MLPrediction,
    MLPredictionExplanation,
    MLTrainingRun,
    MLValidationMetric,
    PaperTrade,
    User,
)
from app.services.quant.engine_bridge import (
    ModelName,
    OHLCValidationError,
    Symbol,
    build_engine_config,
)
from amie.aggregator import aggregate_predictions
from amie.backtest_v2 import run_backtest_v2
from amie.data import categorize_symbol
from amie.market_data import DataProvenanceError, Timeframe, ingest_market_data
from amie.training import run_training_pipeline

router = APIRouter(prefix="/ml", tags=["Phase 11 ML Prediction Engine (Paper Only)"])


class BarInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    timestamp: str
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0


class IngestDataRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbol: Symbol
    timeframe: Timeframe = "1d"
    source_name: str = Field(default="user_upload", min_length=1, max_length=64)
    source_type: Literal["REAL_MARKET", "SYNTHETIC"] = "SYNTHETIC"
    bars: List[BarInput] = Field(min_length=25, max_length=20_000)


class TrainRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbol: Symbol
    timeframe: Timeframe = "1d"
    model: ModelName
    source_type: Literal["REAL_MARKET", "SYNTHETIC"] = "SYNTHETIC"
    feature_set: Literal["basic", "advanced"] = "advanced"
    calibration_method: Literal["platt", "isotonic"] = "platt"
    embargo: int = Field(default=2, ge=0, le=20)
    tune_hyperparams: bool = False
    use_class_weight: bool = True
    bars: List[BarInput] = Field(min_length=120, max_length=20_000)
    settings: Optional[Dict[str, Any]] = None


class PredictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbol: Symbol
    timeframe: Timeframe = "1d"
    rf_prob_up: float = Field(ge=0.0, le=1.0)
    xgb_prob_up: float = Field(ge=0.0, le=1.0)
    market_regime: str = "TRENDING"
    trend_direction: Literal["UP", "DOWN", "FLAT"] = "FLAT"
    atr_fraction: float = Field(default=0.01, gt=0.0)
    is_calibrated: bool = False
    data_quality_status: str = "VALID"
    risk_halted: bool = False
    confidence_threshold: float = Field(default=0.56, ge=0.5, le=0.95)


class PaperTradeCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbol: Symbol
    side: Literal["BUY", "SELL"]
    quantity: float = Field(gt=0.0)
    entry_price: float = Field(gt=0.0)
    prediction_id: Optional[str] = None
    signal_source: str = "AMIE_ENSEMBLE"


@router.get("/health")
def ml_health(current_user: User = Depends(get_current_user)):
    return {
        "status": "ok",
        "module": "Phase 11 Real Market Data & ML Prediction Engine",
        "mode": "paper",
        "live_broker_execution": False,
        "supported_symbols": ["NIFTY50", "EURUSD"],
        "supported_timeframes": ["5m", "15m", "1h", "1d"],
        "supported_models": ["random_forest", "xgboost"],
        "user_id": current_user.id,
    }


@router.get("/data/status")
def market_data_status(
    region: Optional[Literal["INDIA", "GLOBAL"]] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ds_query = db.query(MarketDataset).filter(MarketDataset.user_id == current_user.id)
    if region is not None:
        ds_query = ds_query.filter(MarketDataset.market_region == region)
    datasets = ds_query.all()
    dataset_ids = {d.id for d in datasets}

    ver_query = db.query(DatasetVersion).filter(DatasetVersion.user_id == current_user.id)
    if region is not None:
        ver_query = ver_query.filter(DatasetVersion.dataset_id.in_(dataset_ids)) if dataset_ids else ver_query.filter(False)
    versions = ver_query.order_by(DatasetVersion.created_at.desc()).all()

    bars_q = db.query(
        MarketBar.market_region,
        MarketBar.symbol,
        func.count(MarketBar.id),
        func.max(MarketBar.timestamp),
    )
    if region is not None:
        bars_q = bars_q.filter(MarketBar.market_region == region)
    bars_summary = [
        {
            "market_region": reg,
            "symbol": sym,
            "bar_count": int(cnt),
            "last_timestamp": str(last_ts) if last_ts is not None else None,
        }
        for reg, sym, cnt, last_ts in bars_q.group_by(MarketBar.market_region, MarketBar.symbol).all()
    ]

    return {
        "region_filter": region,
        "dataset_count": len(datasets),
        "version_count": len(versions),
        "datasets": [
            {
                "id": d.id,
                "symbol": d.symbol,
                "timeframe": d.timeframe,
                "source_name": d.source_name,
                "source_type": d.source_type,
                "market_region": d.market_region,
                "exchange": d.exchange,
                "timezone": d.timezone,
                "currency": d.currency,
                "data_source": d.data_source,
            }
            for d in datasets
        ],
        "latest_versions": [
            {
                "id": v.id,
                "version": v.version,
                "checksum_sha256": v.checksum_sha256,
                "source_type": v.source_type,
                "row_count": v.row_count,
                "missing_candle_count": v.missing_candle_count,
                "first_timestamp": v.first_timestamp,
                "last_timestamp": v.last_timestamp,
            }
            for v in versions[:20]
        ],
        "market_bars_summary": bars_summary,
    }


@router.post("/data/ingest")
def ingest_data_endpoint(
    payload: IngestDataRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        df_raw = pd.DataFrame([b.model_dump() for b in payload.bars])
        _, meta = ingest_market_data(
            df_raw,
            symbol=payload.symbol,
            timeframe=payload.timeframe,
            source_name=payload.source_name,
            source_type=payload.source_type,
        )
    except (OHLCValidationError, DataProvenanceError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    dataset = (
        db.query(MarketDataset)
        .filter(
            MarketDataset.user_id == current_user.id,
            MarketDataset.symbol == meta.symbol,
            MarketDataset.timeframe == meta.timeframe,
            MarketDataset.source_type == meta.source_type,
        )
        .first()
    )
    if not dataset:
        sym_meta = categorize_symbol(meta.symbol)
        dataset = MarketDataset(
            user_id=current_user.id,
            symbol=meta.symbol,
            timeframe=meta.timeframe,
            source_name=meta.source_name,
            source_type=meta.source_type,
            market_region=sym_meta.market_region,
            exchange=sym_meta.exchange,
            timezone=sym_meta.timezone_label,
            currency=sym_meta.currency,
            data_source=meta.source_type,
        )
        db.add(dataset)
        db.flush()

    existing_ver = db.query(DatasetVersion).filter(DatasetVersion.version == meta.version).first()
    if existing_ver:
        return {"status": "EXISTS", "metadata": meta.to_dict(), "dataset_version_id": existing_ver.id}

    ver = DatasetVersion(
        user_id=current_user.id,
        dataset_id=dataset.id,
        version=meta.version,
        checksum_sha256=meta.checksum_sha256,
        source_type=meta.source_type,
        row_count=meta.row_count,
        first_timestamp=meta.first_timestamp,
        last_timestamp=meta.last_timestamp,
        missing_candle_count=meta.missing_candle_count,
        corporate_action_adjusted=meta.corporate_action_adjusted,
        metadata_json=json.dumps(meta.to_dict()),
    )
    db.add(ver)
    db.commit()
    db.refresh(ver)
    return {"status": "INGESTED", "dataset_version_id": ver.id, "metadata": meta.to_dict()}


@router.post("/train")
def train_model_endpoint(
    payload: TrainRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        cfg = build_engine_config(payload.settings)
        df_raw = pd.DataFrame([b.model_dump() for b in payload.bars])
        result = run_training_pipeline(
            df_raw,
            payload.symbol,
            payload.model,
            cfg,
            timeframe=payload.timeframe,
            source_type=payload.source_type,
            feature_set=payload.feature_set,
            calibration_method=payload.calibration_method,
            embargo=payload.embargo,
            tune_hyperparams=payload.tune_hyperparams,
            use_class_weight=payload.use_class_weight,
        )
        bt = run_backtest_v2(df_raw, result["predictions_frame"], payload.symbol, cfg)
    except (OHLCValidationError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    sym_meta = categorize_symbol(payload.symbol)
    run = MLTrainingRun(
        user_id=current_user.id,
        symbol=payload.symbol,
        timeframe=payload.timeframe,
        model_name=payload.model,
        feature_set=payload.feature_set,
        calibration_method=payload.calibration_method,
        source_type=payload.source_type,
        market_region=sym_meta.market_region,
        exchange=sym_meta.exchange,
        timezone=sym_meta.timezone_label,
        currency=sym_meta.currency,
        data_source=payload.source_type,
        seed=cfg.seed,
        status="COMPLETED",
        config_json=json.dumps(cfg.model_dump()),
    )
    db.add(run)
    db.flush()

    mv = MLModelVersion(
        user_id=current_user.id,
        training_run_id=run.id,
        model_version=result["model_version"],
        symbol=payload.symbol,
        timeframe=payload.timeframe,
        model_name=payload.model,
        source_type=payload.source_type,
        market_region=sym_meta.market_region,
        exchange=sym_meta.exchange,
        timezone=sym_meta.timezone_label,
        currency=sym_meta.currency,
        data_source=payload.source_type,
        readiness_status=result["readiness"]["readiness_status"],
        is_production_ready=result["readiness"]["is_production_ready"],
        blockers_json=json.dumps(result["readiness"]["blockers"]),
        feature_importance_json=json.dumps(result["feature_importance"]),
    )
    db.add(mv)
    db.flush()

    cal = result["calibration"]
    vm = MLValidationMetric(
        user_id=current_user.id,
        model_version_id=mv.id,
        oos_rows=result["out_of_sample_rows"],
        overall_accuracy=Decimal(str(result["overall_accuracy"])),
        overall_log_loss=Decimal(str(result["overall_log_loss"])),
        raw_brier_score=Decimal(str(cal["raw"]["brier_score"])),
        calibrated_brier_score=Decimal(str(cal["calibrated"]["brier_score"])) if cal.get("calibrated") else None,
        calibrated_ece=Decimal(str(cal["calibrated"]["ece"])) if cal.get("calibrated") else None,
        all_leakage_checks_passed=result["all_leakage_checks_passed"],
        folds_json=json.dumps(result["folds"]),
        calibration_json=json.dumps(cal),
        regime_performance_json=json.dumps(result["regime_performance"]),
    )
    db.add(vm)

    pm = MLPerformanceMetric(
        user_id=current_user.id,
        model_version_id=mv.id,
        metric_scope="BACKTEST",
        status="HEALTHY",
        metrics_json=json.dumps(bt["metrics"]),
        alerts_json="[]",
    )
    db.add(pm)
    db.commit()

    response_payload = {k: v for k, v in result.items() if k != "predictions_frame"}
    response_payload["model_version_id"] = mv.id
    response_payload["training_run_id"] = run.id
    response_payload["backtest_v2_summary"] = {
        "final_equity": bt["final_equity"],
        "halted": bt["halted"],
        "metrics": bt["metrics"],
    }
    return response_payload


@router.post("/evaluate")
def evaluate_endpoint(
    payload: TrainRequest,
    current_user: User = Depends(get_current_user),
):
    try:
        cfg = build_engine_config(payload.settings)
        df_raw = pd.DataFrame([b.model_dump() for b in payload.bars])
        result = run_training_pipeline(
            df_raw,
            payload.symbol,
            payload.model,
            cfg,
            timeframe=payload.timeframe,
            source_type=payload.source_type,
            feature_set=payload.feature_set,
            calibration_method=payload.calibration_method,
            embargo=payload.embargo,
            tune_hyperparams=payload.tune_hyperparams,
            use_class_weight=payload.use_class_weight,
        )
    except (OHLCValidationError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    return {k: v for k, v in result.items() if k != "predictions_frame"}


@router.post("/predict")
def predict_endpoint(
    payload: PredictRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    agg = aggregate_predictions(
        rf_prob_up=payload.rf_prob_up,
        xgb_prob_up=payload.xgb_prob_up,
        market_regime=payload.market_regime,
        trend_direction=payload.trend_direction,
        atr_fraction=payload.atr_fraction,
        is_calibrated=payload.is_calibrated,
        data_quality_status=payload.data_quality_status,
        risk_halted=payload.risk_halted,
        confidence_threshold=payload.confidence_threshold,
    )
    pred = MLPrediction(
        user_id=current_user.id,
        symbol=payload.symbol,
        timeframe=payload.timeframe,
        signal=agg["signal"],
        probability_up=Decimal(str(agg["probability_up"])),
        rf_probability_up=Decimal(str(agg["rf_probability_up"])),
        xgb_probability_up=Decimal(str(agg["xgb_probability_up"])),
        market_regime=agg["market_regime"],
        confidence_level=agg["confidence_level"],
        data_quality_status=agg["data_quality_status"],
    )
    db.add(pred)
    db.flush()

    expl = MLPredictionExplanation(
        user_id=current_user.id,
        prediction_id=pred.id,
        explanations_json=json.dumps(agg["explanations"]),
    )
    db.add(expl)
    db.commit()

    return {"prediction_id": pred.id, **agg}


@router.get("/models")
def list_models(
    region: Optional[Literal["INDIA", "GLOBAL"]] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(MLModelVersion).filter(MLModelVersion.user_id == current_user.id)
    if region is not None:
        query = query.filter(MLModelVersion.market_region == region)
    rows = query.order_by(MLModelVersion.created_at.desc()).all()
    return {
        "region_filter": region,
        "count": len(rows),
        "models": [
            {
                "id": r.id,
                "model_version": r.model_version,
                "symbol": r.symbol,
                "timeframe": r.timeframe,
                "model_name": r.model_name,
                "source_type": r.source_type,
                "market_region": r.market_region,
                "exchange": r.exchange,
                "timezone": r.timezone,
                "currency": r.currency,
                "data_source": r.data_source,
                "is_champion": r.is_champion,
                "artifact_sha256": r.artifact_sha256,
                "readiness_status": r.readiness_status,
                "is_production_ready": r.is_production_ready,
                "blockers": json.loads(r.blockers_json),
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
    }


@router.get("/models/{model_id}/performance")
def get_model_performance(
    model_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    mv = (
        db.query(MLModelVersion)
        .filter(MLModelVersion.id == model_id, MLModelVersion.user_id == current_user.id)
        .first()
    )
    if not mv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Model version not found.")

    vm = db.query(MLValidationMetric).filter(MLValidationMetric.model_version_id == mv.id).first()
    pms = db.query(MLPerformanceMetric).filter(MLPerformanceMetric.model_version_id == mv.id).all()
    return {
        "model_id": mv.id,
        "model_version": mv.model_version,
        "readiness_status": mv.readiness_status,
        "is_production_ready": mv.is_production_ready,
        "validation": {
            "oos_rows": vm.oos_rows,
            "overall_accuracy": float(vm.overall_accuracy),
            "overall_log_loss": float(vm.overall_log_loss),
            "raw_brier_score": float(vm.raw_brier_score) if vm.raw_brier_score is not None else None,
            "calibrated_brier_score": float(vm.calibrated_brier_score) if vm.calibrated_brier_score is not None else None,
            "calibrated_ece": float(vm.calibrated_ece) if vm.calibrated_ece is not None else None,
            "all_leakage_checks_passed": vm.all_leakage_checks_passed,
            "calibration": json.loads(vm.calibration_json),
            "regime_performance": json.loads(vm.regime_performance_json),
        } if vm else None,
        "performance_records": [
            {
                "scope": p.metric_scope,
                "status": p.status,
                "metrics": json.loads(p.metrics_json),
                "alerts": json.loads(p.alerts_json),
            }
            for p in pms
        ],
    }


@router.post("/paper-trades")
def create_paper_trade(
    payload: PaperTradeCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    cost_rate = Decimal("0.0003") if payload.symbol == "NIFTY50" else Decimal("0.0001")
    entry_cost = Decimal(str(payload.quantity)) * Decimal(str(payload.entry_price)) * cost_rate
    pt = PaperTrade(
        user_id=current_user.id,
        prediction_id=payload.prediction_id,
        symbol=payload.symbol,
        side=payload.side,
        quantity=Decimal(str(payload.quantity)),
        entry_price=Decimal(str(payload.entry_price)),
        entry_cost=entry_cost,
        exit_cost=Decimal("0"),
        status="OPEN",
        signal_source=payload.signal_source,
        entry_time=datetime.utcnow(),
    )
    db.add(pt)
    db.commit()
    db.refresh(pt)
    return {
        "id": pt.id,
        "symbol": pt.symbol,
        "side": pt.side,
        "quantity": float(pt.quantity),
        "entry_price": float(pt.entry_price),
        "entry_cost": float(pt.entry_cost),
        "status": pt.status,
        "mode": "paper",
        "live_execution": False,
    }


@router.get("/paper-trades")
def list_paper_trades(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = (
        db.query(PaperTrade)
        .filter(PaperTrade.user_id == current_user.id)
        .order_by(PaperTrade.entry_time.desc())
        .all()
    )
    return {
        "count": len(rows),
        "paper_trades": [
            {
                "id": r.id,
                "symbol": r.symbol,
                "side": r.side,
                "quantity": float(r.quantity),
                "entry_price": float(r.entry_price),
                "exit_price": float(r.exit_price) if r.exit_price is not None else None,
                "entry_cost": float(r.entry_cost),
                "exit_cost": float(r.exit_cost),
                "realized_pnl": float(r.realized_pnl) if r.realized_pnl is not None else None,
                "status": r.status,
                "entry_time": r.entry_time.isoformat(),
            }
            for r in rows
        ],
    }
