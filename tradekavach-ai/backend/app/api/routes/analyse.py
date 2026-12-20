"""Unified one-click multi-market orchestration endpoint (`POST /api/v1/analyse`).

Runs automated ETL sync -> validation -> TrueProfit/behaviour/risk/ML -> insights -> report summary
silently in a single call, strictly isolated by `INDIA` vs `GLOBAL` and paper-only (`RESEARCH_ONLY`).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import ExecutedTrade, MarketBar, RiskAlert, User
from app.services.ml_ingestion_worker import run_etl_ingestion
from app.services.quant.engine_bridge import _ensure_quant_engine_on_path

_ensure_quant_engine_on_path()

from amie.aggregator import aggregate_predictions  # noqa: E402
from amie.config import EngineConfig  # noqa: E402
from amie.data import categorize_symbol, get_provider_for_region  # noqa: E402
from amie.features import compute_features  # noqa: E402
from amie.regime import detect_regimes  # noqa: E402
from amie.training import run_training_pipeline  # noqa: E402

router = APIRouter(prefix="/analyse", tags=["Unified Market Analysis"])

MarketChoice = Literal["INDIA", "GLOBAL"]


class AnalyseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    market: MarketChoice


@router.post("")
def run_unified_analysis(
    payload: AnalyseRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    market = payload.market
    benchmark = "NIFTY50" if market == "INDIA" else "EURUSD"
    sym_meta = categorize_symbol(benchmark)

    # 1. Automated regional ETL sync + OHLC validation
    etl_report = run_etl_ingestion(
        db,
        region=market,
        timeframe="1d",
        lookback_bars=240,
        force=True,
        user_id=current_user.id,
    )
    reg_report = etl_report["regions"][0] if etl_report.get("regions") else {}

    # 2. Load regional benchmark bars for ML outlook + regime detection
    provider = get_provider_for_region(market)
    batch = provider.fetch_ohlcv(benchmark, timeframe="1d", lookback_bars=240)
    bars_df = batch.bars

    cfg = EngineConfig()
    ml_res = run_training_pipeline(
        bars_df,
        benchmark,
        "random_forest",
        cfg,
        timeframe="1d",
        source_type="REAL_MARKET" if batch.data_source == "REAL_MARKET" else "SYNTHETIC",
        feature_set="basic",
        calibration_method="platt",
    )
    preds_df = ml_res["predictions_frame"]
    latest_prob = float(preds_df["raw_probability_up"].iloc[-1]) if len(preds_df) else 0.5
    regimes = detect_regimes(bars_df)
    latest_regime = str(regimes["composite_regime"].iloc[-1]) if len(regimes) else "TRENDING"
    feats = compute_features(bars_df)
    latest_atr = float(feats["atr_fraction"].dropna().iloc[-1]) if len(feats["atr_fraction"].dropna()) else 0.01
    ema_gap = float(feats["ema_gap"].dropna().iloc[-1]) if len(feats["ema_gap"].dropna()) else 0.0
    trend_dir: Literal["UP", "DOWN", "FLAT"] = "UP" if ema_gap > 0.002 else ("DOWN" if ema_gap < -0.002 else "FLAT")

    agg = aggregate_predictions(
        rf_prob_up=latest_prob,
        xgb_prob_up=latest_prob,
        market_regime=latest_regime,
        trend_direction=trend_dir,
        atr_fraction=max(latest_atr, 1e-4),
        is_calibrated=True,
        data_quality_status="VALID" if batch.data_source == "REAL_MARKET" else "SYNTHETIC_OK",
    )

    # 3. User's TrueProfit & Risk summary (strictly isolated to current_user)
    trades = (
        db.query(ExecutedTrade)
        .filter(ExecutedTrade.user_id == current_user.id, ExecutedTrade.is_demo_data == False)  # noqa: E712
        .all()
    )
    total_trades = len(trades)
    gross_pnl = round(sum(float(t.gross_pnl) for t in trades), 2)
    total_charges = round(sum(float(t.total_charges) for t in trades), 2)
    net_pnl = round(sum(float(t.net_pnl) for t in trades), 2)
    wins = sum(1 for t in trades if float(t.net_pnl) > 0)
    win_rate = round((wins / total_trades) * 100.0, 1) if total_trades > 0 else 0.0

    active_alerts = (
        db.query(func.count(RiskAlert.id))
        .filter(RiskAlert.user_id == current_user.id, RiskAlert.acknowledged_at.is_(None))
        .scalar()
        or 0
    )
    bar_count = (
        db.query(func.count(MarketBar.id))
        .filter(MarketBar.market_region == market)
        .scalar()
        or 0
    )

    insights: List[str] = [
        f"{market} pipeline synced {bar_count} validated bars ({sym_meta.exchange} · {sym_meta.timezone_label} · {sym_meta.currency}).",
        f"Benchmark {benchmark} regime is {latest_regime} ({trend_dir} trend) with research-only signal {agg['signal']} ({agg['probability_up']:.1%}).",
        (
            f"Account TrueProfit across {total_trades} trades: Net P&L {net_pnl:,.2f} (Win rate {win_rate}%)."
            if total_trades > 0
            else "No executed account trades recorded yet; market ML & risk engines are active."
        ),
    ]

    now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    return {
        "market": market,
        "mode": "RESEARCH_ONLY",
        "live_execution": False,
        "market_meta": {
            "market_region": sym_meta.market_region,
            "exchange": sym_meta.exchange,
            "timezone": sym_meta.timezone_label,
            "currency": sym_meta.currency,
            "benchmark_symbol": benchmark,
            "data_source": batch.data_source,
        },
        "sync": {
            "status": reg_report.get("status", "COMPLETED"),
            "bars_inserted": int(reg_report.get("bars_inserted", 0)),
            "total_region_bars": int(bar_count),
            "symbols_updated": reg_report.get("symbols_updated", []),
            "last_synced_at": now_iso,
        },
        "analytics": {
            "total_trades": total_trades,
            "gross_pnl": gross_pnl,
            "total_charges": total_charges,
            "net_pnl": net_pnl,
            "win_rate": win_rate,
        },
        "ml_outlook": {
            "symbol": benchmark,
            "signal": agg["signal"],
            "probability_up": round(float(agg["probability_up"]), 4),
            "market_regime": latest_regime,
            "trend_direction": trend_dir,
            "confidence_level": agg["confidence_level"],
            "atr_fraction": round(latest_atr, 5),
            "oos_accuracy": round(float(ml_res["overall_accuracy"]), 4),
        },
        "risk_and_behaviour": {
            "risk_status": "ALERT" if active_alerts > 0 else "HEALTHY",
            "active_alerts": int(active_alerts),
        },
        "insights": insights,
        "report_summary": {
            "headline": f"{market} Market Analysis ({benchmark} · {agg['signal']})",
            "generated_at": now_iso,
            "non_advisory_notice": "Paper-only RESEARCH_ONLY intelligence. No live orders or investment advice.",
        },
    }
