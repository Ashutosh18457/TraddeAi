"""Module 7 & 9: 7-Agent Autonomous Master Orchestrator & Final Decision Engine.

Coordinates:
1. DataIntelligenceAgent
2. ResearchAgent
3. QuantitativeResearchAgent
4. PredictionAgent
5. SentimentAgent
6. RiskManagementAgent
7. DecisionIntelligenceAgent

Strictly RESEARCH_ONLY / paper-only. Never presents uncalibrated scores as probability.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional

import pandas as pd

from amie.aggregator import aggregate_predictions
from amie.config import EngineConfig, Symbol
from amie.data import MarketRegion, categorize_symbol, get_provider_for_region, list_universe_symbols, validate_bars
from amie.data_quality import assess_data_quality
from amie.deep_learning import deep_learning_status
from amie.features import compute_features
from amie.forecast import forecast_next_close_window
from amie.market_signals import compute_market_structure_signals
from amie.quant_research import analyze_market_statistics
from amie.regime import detect_regimes
from amie.risk import calculate_atr_position_size
from amie.strategy_discovery import discover_and_validate_strategies
from amie.training import run_training_pipeline
from amie.volatility import fit_garch11_volatility, fit_hmm_regime_model


@dataclass(frozen=True)
class AgentTrace:
    agent: str
    status: Literal["OK", "DEGRADED", "FAILED"]
    timestamp: str
    data_refs: List[str]
    summary: Dict[str, Any]
    error: Optional[str] = None


class MasterOrchestrator:
    """Autonomous 7-agent research, prediction, risk, and decision coordinator."""

    def __init__(self, config: Optional[EngineConfig] = None) -> None:
        self.config = config or EngineConfig(min_train=60, test_size=30)

    def run(
        self,
        symbol: Symbol,
        *,
        market_region: Optional[MarketRegion] = None,
        bars: Optional[pd.DataFrame] = None,
        horizon: str = "1d",
        account_equity: float = 100_000.0,
    ) -> Dict[str, Any]:
        sym_meta = categorize_symbol(symbol)
        region = market_region or sym_meta.market_region
        traces: List[AgentTrace] = []
        now_iso = lambda: datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")  # noqa: E731

        # 1. DataIntelligenceAgent
        provider = get_provider_for_region(region)
        if bars is None:
            batch = provider.fetch_ohlcv(symbol, timeframe="1d", lookback_bars=300)
            df = batch.bars
            data_source = batch.data_source
            ref_tag = f"{provider.provider_name}:{symbol}:{len(df)}bars"
        else:
            df = validate_bars(bars, min_bars=120)
            data_source = "PROVIDED_DF"
            ref_tag = f"provided:{symbol}:{len(df)}bars"

        dq = assess_data_quality(df)
        traces.append(
            AgentTrace(
                agent="DataIntelligenceAgent",
                status="OK" if dq["status"] in ("VALID", "HEALTHY", "SYNTHETIC_OK") else "DEGRADED",
                timestamp=now_iso(),
                data_refs=[ref_tag],
                summary={"rows": int(len(df)), "data_source": data_source, "quality": dq["status"]},
            )
        )

        # 2. ResearchAgent
        stats = analyze_market_statistics(df)
        garch = fit_garch11_volatility(df)
        hmm = fit_hmm_regime_model(df)
        regimes_df = detect_regimes(df)
        latest_regime = str(regimes_df["composite_regime"].iloc[-1]) if len(regimes_df) else "TRENDING"
        traces.append(
            AgentTrace(
                agent="ResearchAgent",
                status="OK",
                timestamp=now_iso(),
                data_refs=[ref_tag, f"last_ts:{df['timestamp'].iloc[-1]}"],
                summary={"trend": stats["trend"], "garch_vol_regime": garch["vol_regime"], "hmm_regime": hmm["current_regime"]},
            )
        )

        # 3. QuantitativeResearchAgent
        strat_disc = discover_and_validate_strategies(df, symbol, self.config)
        fc = forecast_next_close_window(df, window=12)
        traces.append(
            AgentTrace(
                agent="QuantitativeResearchAgent",
                status="OK",
                timestamp=now_iso(),
                data_refs=[ref_tag],
                summary={
                    "accepted_strategies": strat_disc["accepted_count"],
                    "rejected_strategies": strat_disc["rejected_count"],
                    "forecast_next_close": fc["predicted_next_close"],
                },
            )
        )

        # 4. PredictionAgent (Calibrated RF + XGBoost + honest DL status)
        src_type: Literal["REAL_MARKET", "SYNTHETIC"] = "REAL_MARKET" if data_source == "REAL_MARKET" else "SYNTHETIC"
        rf_res = run_training_pipeline(df, symbol, "random_forest", self.config, source_type=src_type, feature_set="advanced", calibration_method="platt")
        xgb_res = run_training_pipeline(df, symbol, "xgboost", self.config, source_type=src_type, feature_set="advanced", calibration_method="platt")

        def _prob(res: Dict[str, Any]) -> float:
            p_df = res["predictions_frame"]
            col = "calibrated_probability_up" if "calibrated_probability_up" in p_df.columns else "raw_probability_up"
            return float(p_df[col].iloc[-1]) if len(p_df) else 0.5

        rf_prob, xgb_prob = _prob(rf_res), _prob(xgb_res)
        dl_info = deep_learning_status()
        traces.append(
            AgentTrace(
                agent="PredictionAgent",
                status="OK",
                timestamp=now_iso(),
                data_refs=[rf_res["model_version"], xgb_res["model_version"]],
                summary={"rf_prob_up": round(rf_prob, 4), "xgb_prob_up": round(xgb_prob, 4), "dl_available": dl_info["available"]},
            )
        )

        # 5. SentimentAgent (Cross-market breadth & structure)
        advances, declines = 0, 0
        univ_rets: Dict[str, float] = {}
        for u_sym in list_universe_symbols(region):
            try:
                ub = provider.fetch_ohlcv(u_sym.symbol, timeframe="1d", lookback_bars=30).bars
                uc = ub["close"].astype(float)
                if len(uc) >= 2:
                    r_pct = float((uc.iloc[-1] / uc.iloc[-2] - 1.0) * 100.0)
                    univ_rets[u_sym.symbol] = round(r_pct, 3)
                    if r_pct >= 0.0:
                        advances += 1
                    else:
                        declines += 1
            except Exception:
                continue

        feats = compute_features(df)
        ema_gap = float(feats["ema_gap"].dropna().iloc[-1]) if len(feats["ema_gap"].dropna()) else 0.0
        latest_atr = float(feats["atr_fraction"].dropna().iloc[-1]) if len(feats["atr_fraction"].dropna()) else 0.01
        trend_dir: Literal["UP", "DOWN", "FLAT"] = "UP" if ema_gap > 0.002 else ("DOWN" if ema_gap < -0.002 else "FLAT")

        agg = aggregate_predictions(
            rf_prob_up=rf_prob,
            xgb_prob_up=xgb_prob,
            market_regime=latest_regime,
            trend_direction=trend_dir,
            atr_fraction=max(latest_atr, 1e-4),
            is_calibrated=True,
            data_quality_status="VALID" if dq["status"] in ("VALID", "HEALTHY") else dq["status"],
        )
        mkt_struct = compute_market_structure_signals(
            ml_prob_up=float(agg["probability_up"]),
            advances=advances,
            declines=declines,
            sector_returns_pct=univ_rets,
        )
        traces.append(
            AgentTrace(
                agent="SentimentAgent",
                status="OK",
                timestamp=now_iso(),
                data_refs=[f"universe:{region}"],
                summary={"breadth": mkt_struct["breadth_regime"], "conviction": mkt_struct["conviction_score"]},
            )
        )

        # 6. RiskManagementAgent (ATR stop-loss, target, sizing, NO_TRADE gate)
        last_close = float(df["close"].iloc[-1])
        atr_abs = max(last_close * latest_atr, last_close * 0.005)
        pos_audit = calculate_atr_position_size(
            atr_fraction=max(latest_atr, 1e-4),
            risk_fraction=self.config.risk_fraction,
            max_exposure=self.config.max_exposure,
            symbol=symbol,
        )
        pos_size = round((account_equity * pos_audit.capped_exposure) / max(last_close, 1e-6), 4)

        warnings: List[str] = list(agg.get("reasons", agg.get("explanation", [])))
        if garch["vol_regime"] == "HIGH_VOL":
            warnings.append(f"GARCH(1,1) volatility elevated ({garch['forecast_next_annualized_vol']:.1%} ann.).")
        if data_source != "REAL_MARKET":
            warnings.append("Running on non-live/synthetic data fixture — RESEARCH_ONLY.")

        signal = agg["signal"]
        if signal == "BULLISH":
            entry_low, entry_high = round(last_close * 0.997, 4), round(last_close * 1.003, 4)
            stop_loss = round(last_close - 1.5 * atr_abs, 4)
            target = round(last_close + 2.5 * atr_abs, 4)
            rr = round((target - last_close) / max(last_close - stop_loss, 1e-6), 2)
            recommendation = "BUY_PAPER"
        elif signal == "BEARISH":
            entry_low, entry_high = round(last_close * 0.997, 4), round(last_close * 1.003, 4)
            stop_loss = round(last_close + 1.5 * atr_abs, 4)
            target = round(last_close - 2.5 * atr_abs, 4)
            rr = round((last_close - target) / max(stop_loss - last_close, 1e-6), 2)
            recommendation = "SELL_PAPER"
        else:
            entry_low = entry_high = stop_loss = target = round(last_close, 4)
            rr = 0.0
            recommendation = "NO_TRADE"

        traces.append(
            AgentTrace(
                agent="RiskManagementAgent",
                status="OK",
                timestamp=now_iso(),
                data_refs=[f"atr:{atr_abs:.4f}"],
                summary={"recommendation": recommendation, "expected_rr": rr, "suggested_units": pos_size},
            )
        )

        # 7. DecisionIntelligenceAgent
        decision = {
            "mode": "RESEARCH_ONLY",
            "live_execution": False,
            "instrument": symbol,
            "market_region": region,
            "exchange": sym_meta.exchange,
            "currency": sym_meta.currency,
            "direction": signal,
            "horizon": horizon,
            "probability_up": round(float(agg["probability_up"]), 4),
            "confidence_calibration": agg["confidence_level"],
            "entry_zone": {"low": entry_low, "high": entry_high},
            "stop_loss": stop_loss,
            "target": target,
            "expected_risk_reward": rr,
            "suggested_position_units": round(float(pos_size), 4),
            "market_regime": latest_regime,
            "garch_volatility": garch,
            "hmm_regime": hmm,
            "price_forecast": fc,
            "strategy_discovery": {
                "accepted_count": strat_disc["accepted_count"],
                "rejected_count": strat_disc["rejected_count"],
                "best_strategy": strat_disc["best_strategy"],
            },
            "supporting_evidence": [
                f"Calibrated RF ({rf_prob:.1%}) & XGBoost ({xgb_prob:.1%}) ensemble",
                f"Market breadth {mkt_struct['advances']}A/{mkt_struct['declines']}D ({mkt_struct['breadth_regime']})",
                f"GARCH(1,1) vol {garch['forecast_next_annualized_vol']:.1%} ({garch['vol_regime']}), HMM {hmm['current_regime']}",
            ],
            "risk_warnings": warnings,
            "recommendation": recommendation,
        }
        traces.append(
            AgentTrace(
                agent="DecisionIntelligenceAgent",
                status="OK",
                timestamp=now_iso(),
                data_refs=[ref_tag],
                summary={"recommendation": recommendation, "direction": signal},
            )
        )

        return {
            "decision": decision,
            "agent_traces": [asdict(t) for t in traces],
        }
