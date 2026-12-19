"""Autonomous Self-Retraining Orchestrator with Drift Detection & Champion-vs-Challenger Gate.

Strictly paper-only / RESEARCH_ONLY — never places live orders and never blindly overwrites
an active Champion model.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, brier_score_loss, log_loss

from amie.calibration import ProbabilityCalibrator
from amie.config import EngineConfig
from amie.data import MarketRegion, categorize_symbol, validate_bars
from amie.features import ADVANCED_FEATURES, FEATURES, build_advanced_dataset, build_dataset
from amie.monitoring import monitor_model_health
from amie.regime import detect_regimes
from amie.training import _build_in_fold_pipeline, run_training_pipeline

CandidateModelType = Literal["random_forest", "xgboost", "soft_ensemble"]


@dataclass(frozen=True)
class DriftThresholds:
    max_pred_psi: float = 0.25
    max_brier_degradation: float = 0.03
    max_accuracy_drop: float = 0.06
    max_brier_score: float = 0.28


@dataclass(frozen=True)
class HoldoutMetrics:
    accuracy: float
    brier_score: float
    log_loss: float
    sharpe_ratio: float
    max_drawdown: float
    holdout_rows: int


@dataclass
class ModelArtifactBundle:
    version_tag: str
    symbol: str
    market_region: MarketRegion
    exchange: str
    timezone_label: str
    currency: str
    data_source: str
    model_type: CandidateModelType
    feature_set: Literal["basic", "advanced"]
    feature_columns: List[str]
    pipelines: Dict[str, Any]
    calibrator: Optional[ProbabilityCalibrator]
    train_ref_probs: np.ndarray
    train_ref_accuracy: float
    train_ref_brier: float
    holdout_metrics: HoldoutMetrics
    readiness_status: str = "RESEARCH_ONLY"
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"))

    def predict_proba_up(self, X: pd.DataFrame) -> np.ndarray:
        cols = [c for c in self.feature_columns if c in X.columns]
        X_sub = X.loc[:, cols]
        probs = [np.asarray(pipe.predict_proba(X_sub)[:, 1], dtype=float) for pipe in self.pipelines.values()]
        raw_prob = np.mean(probs, axis=0)
        if self.calibrator is not None:
            return np.clip(np.asarray(self.calibrator.transform(raw_prob), dtype=float), 1e-6, 1.0 - 1e-6)
        return np.clip(raw_prob, 1e-6, 1.0 - 1e-6)


@dataclass(frozen=True)
class PromotionDecision:
    promoted: bool
    action: str  # PROMOTED | DISCARDED | NO_RETRAIN_NEEDED
    version_tag: Optional[str]
    artifact_path: Optional[str]
    artifact_sha256: Optional[str]
    drift_triggered: bool
    drift_report: Dict[str, Any]
    champion_metrics: Optional[Dict[str, Any]]
    challenger_metrics: Optional[Dict[str, Any]]
    reasons: List[str]
    audit_report_path: str


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _next_semver(current_tag: Optional[str]) -> str:
    if not current_tag or not current_tag.startswith("v"):
        return "v1.0.0"
    parts = current_tag[1:].split(".")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        return "v1.0.0"
    major, minor, patch = int(parts[0]), int(parts[1]), int(parts[2])
    return f"v{major}.{minor + 1}.{patch}"


def _split_features_target(
    bars: pd.DataFrame,
    feature_set: Literal["basic", "advanced"],
) -> Tuple[pd.DataFrame, pd.Series, List[str]]:
    if feature_set == "advanced":
        ds = build_advanced_dataset(bars)
        cols = list(ADVANCED_FEATURES)
    else:
        ds = build_dataset(bars)
        cols = list(FEATURES)
    return ds.loc[:, cols], ds["target"].astype(int), cols


def _compute_holdout_metrics(
    bundle: ModelArtifactBundle,
    holdout_bars: pd.DataFrame,
    *,
    cost_rate: float = 0.0003,
) -> HoldoutMetrics:
    X_ho, y_ho, _ = _split_features_target(holdout_bars, bundle.feature_set)

    probs = bundle.predict_proba_up(X_ho)
    preds = (probs >= 0.5).astype(int)
    acc = float(accuracy_score(y_ho, preds))
    brier = float(brier_score_loss(y_ho, probs))
    ll = float(log_loss(y_ho, probs, labels=[0, 1]))

    # Paper-only directional return simulation on holdout window
    close_ret = holdout_bars["close"].pct_change().shift(-1).loc[X_ho.index].fillna(0.0).to_numpy(dtype=float)
    pos = np.where(probs >= 0.55, 1.0, np.where(probs <= 0.45, -1.0, 0.0))
    turnover = np.abs(np.diff(np.concatenate([[0.0], pos])))
    strat_ret = pos * close_ret - turnover * cost_rate

    std = float(np.std(strat_ret, ddof=1)) if len(strat_ret) > 1 else 0.0
    sharpe = float(np.mean(strat_ret) / std * np.sqrt(252.0)) if std > 1e-12 else 0.0
    equity = np.cumprod(1.0 + strat_ret)
    peaks = np.maximum.accumulate(equity)
    drawdowns = (peaks - equity) / np.maximum(peaks, 1e-12)
    max_dd = float(np.max(drawdowns)) if len(drawdowns) > 0 else 0.0

    return HoldoutMetrics(
        accuracy=round(acc, 6),
        brier_score=round(brier, 6),
        log_loss=round(ll, 6),
        sharpe_ratio=round(sharpe, 6),
        max_drawdown=round(max_dd, 6),
        holdout_rows=int(len(X_ho)),
    )


class RetrainOrchestrator:
    """Autonomous multi-market self-retraining orchestrator with Champion/Challenger gate."""

    def __init__(
        self,
        registry_dir: str | Path,
        *,
        drift_thresholds: Optional[DriftThresholds] = None,
        config: Optional[EngineConfig] = None,
    ) -> None:
        self.registry_dir = Path(registry_dir)
        self.registry_dir.mkdir(parents=True, exist_ok=True)
        self.drift_thresholds = drift_thresholds or DriftThresholds()
        self.config = config or EngineConfig()

    def _key_dir(self, market_region: MarketRegion, symbol: str) -> Path:
        d = self.registry_dir / market_region / symbol.upper()
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _registry_path(self, market_region: MarketRegion, symbol: str) -> Path:
        return self._key_dir(market_region, symbol) / "registry.json"

    def load_registry(self, market_region: MarketRegion, symbol: str) -> Dict[str, Any]:
        reg_path = self._registry_path(market_region, symbol)
        if not reg_path.exists():
            return {
                "mode": "RESEARCH_ONLY",
                "market_region": market_region,
                "symbol": symbol.upper(),
                "active_champion": None,
                "previous_champions": [],
                "audit_history": [],
            }
        return json.loads(reg_path.read_text(encoding="utf-8"))

    def _save_registry(self, market_region: MarketRegion, symbol: str, reg: Dict[str, Any]) -> None:
        self._registry_path(market_region, symbol).write_text(json.dumps(reg, indent=2), encoding="utf-8")

    def load_active_champion(self, market_region: MarketRegion, symbol: str) -> Optional[ModelArtifactBundle]:
        reg = self.load_registry(market_region, symbol)
        active = reg.get("active_champion")
        if not active:
            return None
        art_path = Path(active["artifact_path"])
        if not art_path.exists():
            return None
        if _sha256_file(art_path) != active["artifact_sha256"]:
            raise RuntimeError(f"Champion artifact checksum mismatch for {symbol} ({market_region}): {art_path}")
        return joblib.load(art_path)

    def check_drift(
        self,
        champion: Optional[ModelArtifactBundle],
        recent_bars: pd.DataFrame,
    ) -> Tuple[bool, Dict[str, Any]]:
        if champion is None:
            return True, {"status": "NO_CHAMPION", "reason": "No active champion registered."}

        X_cur, y_cur, _ = _split_features_target(recent_bars, champion.feature_set)

        cur_probs = champion.predict_proba_up(X_cur)
        cur_preds = (cur_probs >= 0.5).astype(int)
        cur_acc = float(accuracy_score(y_cur, cur_preds))
        cur_brier = float(brier_score_loss(y_cur, cur_probs))
        cur_regimes = detect_regimes(recent_bars).loc[X_cur.index]

        health = monitor_model_health(
            ref_probabilities=champion.train_ref_probs,
            cur_probabilities=cur_probs,
            ref_accuracy=champion.train_ref_accuracy,
            cur_accuracy=cur_acc,
            ref_brier=champion.train_ref_brier,
            cur_brier=cur_brier,
            cur_regimes=cur_regimes,
        )

        reasons: List[str] = []
        if health["prediction_psi"] >= self.drift_thresholds.max_pred_psi:
            reasons.append(f"Prediction PSI {health['prediction_psi']:.3f} >= {self.drift_thresholds.max_pred_psi:.3f}")
        if health["brier_delta"] is not None and health["brier_delta"] >= self.drift_thresholds.max_brier_degradation:
            reasons.append(f"Brier degraded by +{health['brier_delta']:.4f} >= {self.drift_thresholds.max_brier_degradation:.4f}")
        if health["accuracy_delta"] is not None and health["accuracy_delta"] <= -self.drift_thresholds.max_accuracy_drop:
            reasons.append(f"Accuracy dropped by {abs(health['accuracy_delta']):.4f} >= {self.drift_thresholds.max_accuracy_drop:.4f}")
        if cur_brier >= self.drift_thresholds.max_brier_score:
            reasons.append(f"Current Brier {cur_brier:.4f} >= max {self.drift_thresholds.max_brier_score:.4f}")

        health["current_accuracy"] = round(cur_acc, 6)
        health["current_brier"] = round(cur_brier, 6)
        health["trigger_reasons"] = reasons
        return len(reasons) > 0, health

    def _train_challenger(
        self,
        train_bars: pd.DataFrame,
        holdout_bars: pd.DataFrame,
        *,
        symbol: str,
        market_region: MarketRegion,
        model_type: CandidateModelType,
        feature_set: Literal["basic", "advanced"],
        data_source: str,
        version_tag: str,
    ) -> ModelArtifactBundle:
        sym_meta = categorize_symbol(symbol)
        if sym_meta.market_region != market_region:
            raise ValueError(
                f"Region isolation error: symbol {symbol} belongs to {sym_meta.market_region}, not {market_region}."
            )

        X_tr, y_tr, feat_cols = _split_features_target(train_bars, feature_set)

        # Purged walk-forward validation check via existing training pipeline
        base_models: List[str] = ["random_forest", "xgboost"] if model_type == "soft_ensemble" else [model_type]
        for m in base_models:
            wf = run_training_pipeline(
                train_bars,
                symbol,
                m,  # type: ignore[arg-type]
                self.config,
                source_type="REAL_MARKET" if data_source == "REAL_MARKET" else "SYNTHETIC",
                feature_set=feature_set,
                calibration_method="platt",
            )
            if not wf["all_leakage_checks_passed"]:
                raise RuntimeError(f"Walk-forward leakage check failed for {m}.")

        # Fit final candidate pipelines on train_bars (split 80/20 internally for Platt calibration)
        split_idx = max(int(len(X_tr) * 0.8), 40)
        X_fit, y_fit = X_tr.iloc[:split_idx], y_tr.iloc[:split_idx]
        X_cal, y_cal = X_tr.iloc[split_idx:], y_tr.iloc[split_idx:]

        pipelines: Dict[str, Any] = {}
        cal_probs_list: List[np.ndarray] = []
        for m in base_models:
            pos_count = int((y_fit == 1).sum())
            neg_count = int((y_fit == 0).sum())
            spw = float(neg_count / max(pos_count, 1))
            pipe = _build_in_fold_pipeline(
                m,  # type: ignore[arg-type]
                seed=self.config.seed,
                use_class_weight=True,
                scale_pos_weight=spw,
            )
            pipe.fit(X_fit, y_fit)
            pipelines[m] = pipe
            if len(X_cal) >= 20 and len(np.unique(y_cal)) > 1:
                cal_probs_list.append(np.asarray(pipe.predict_proba(X_cal)[:, 1], dtype=float))

        calibrator: Optional[ProbabilityCalibrator] = None
        if cal_probs_list and len(np.unique(y_cal)) > 1:
            cal_raw = np.mean(cal_probs_list, axis=0)
            calibrator = ProbabilityCalibrator(method="platt").fit(cal_raw, y_cal.to_numpy(dtype=int))

        bundle = ModelArtifactBundle(
            version_tag=version_tag,
            symbol=symbol.upper(),
            market_region=market_region,
            exchange=sym_meta.exchange,
            timezone_label=sym_meta.timezone_label,
            currency=sym_meta.currency,
            data_source=data_source,
            model_type=model_type,
            feature_set=feature_set,
            feature_columns=feat_cols,
            pipelines=pipelines,
            calibrator=calibrator,
            train_ref_probs=np.array([0.5]),
            train_ref_accuracy=0.5,
            train_ref_brier=0.25,
            holdout_metrics=HoldoutMetrics(0.0, 0.25, 0.69, 0.0, 0.0, 0),
        )

        ref_probs = bundle.predict_proba_up(X_tr)
        bundle.train_ref_probs = ref_probs
        bundle.train_ref_accuracy = float(accuracy_score(y_tr, (ref_probs >= 0.5).astype(int)))
        bundle.train_ref_brier = float(brier_score_loss(y_tr, ref_probs))
        bundle.holdout_metrics = _compute_holdout_metrics(
            bundle,
            holdout_bars,
            cost_rate=sym_meta.cost_bps / 10_000.0,
        )
        return bundle

    def run_cycle(
        self,
        bars: pd.DataFrame,
        *,
        symbol: str,
        market_region: MarketRegion,
        model_type: CandidateModelType = "random_forest",
        feature_set: Literal["basic", "advanced"] = "basic",
        data_source: str = "REAL_MARKET",
        holdout_size: int = 80,
        force_retrain: bool = False,
        min_brier_improvement: float = 0.002,
    ) -> PromotionDecision:
        """Execute 1 full autonomous Load -> Drift Check -> Train -> Champion/Challenger -> Registry cycle."""
        df = validate_bars(bars, min_bars=180)
        if len(df) <= holdout_size + 120:
            raise ValueError(f"Need > {holdout_size + 120} bars for train+holdout split; got {len(df)}.")

        train_bars = df.iloc[:-holdout_size].reset_index(drop=True)
        holdout_bars = df.iloc[-holdout_size:].reset_index(drop=True)

        reg = self.load_registry(market_region, symbol)
        champion = self.load_active_champion(market_region, symbol)

        drift_triggered, drift_report = self.check_drift(champion, holdout_bars)
        key_dir = self._key_dir(market_region, symbol)
        audit_path = key_dir / f"audit_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.json"

        if champion is not None and not drift_triggered and not force_retrain:
            decision = PromotionDecision(
                promoted=False,
                action="NO_RETRAIN_NEEDED",
                version_tag=champion.version_tag,
                artifact_path=reg["active_champion"]["artifact_path"],
                artifact_sha256=reg["active_champion"]["artifact_sha256"],
                drift_triggered=False,
                drift_report=drift_report,
                champion_metrics=asdict(champion.holdout_metrics),
                challenger_metrics=None,
                reasons=["Drift thresholds not breached and force_retrain=False; keeping active Champion."],
                audit_report_path=str(audit_path),
            )
            audit_path.write_text(json.dumps(asdict(decision), indent=2), encoding="utf-8")
            return decision

        current_tag = reg["active_champion"]["version_tag"] if reg.get("active_champion") else None
        candidate_tag = _next_semver(current_tag)
        challenger = self._train_challenger(
            train_bars,
            holdout_bars,
            symbol=symbol,
            market_region=market_region,
            model_type=model_type,
            feature_set=feature_set,
            data_source=data_source,
            version_tag=candidate_tag,
        )

        ch_metrics = challenger.holdout_metrics
        reasons: List[str] = []
        promoted = False

        if ch_metrics.max_drawdown > self.config.max_drawdown:
            reasons.append(
                f"Challenger holdout max_drawdown {ch_metrics.max_drawdown:.4f} exceeds limit {self.config.max_drawdown:.4f}."
            )
            champ_metrics_dict = asdict(_compute_holdout_metrics(champion, holdout_bars)) if champion else None
        elif champion is None:
            promoted = True
            reasons.append("No active Champion existed; Challenger passed holdout & drawdown checks.")
            champ_metrics_dict = None
        else:
            champ_ho = _compute_holdout_metrics(champion, holdout_bars)
            champ_metrics_dict = asdict(champ_ho)
            brier_ok = ch_metrics.brier_score <= champ_ho.brier_score - min_brier_improvement
            acc_ok = ch_metrics.accuracy >= champ_ho.accuracy
            sharpe_ok = ch_metrics.sharpe_ratio >= champ_ho.sharpe_ratio
            if brier_ok and (acc_ok or sharpe_ok):
                promoted = True
                reasons.append(
                    f"Challenger beat Champion on untouched holdout (brier {ch_metrics.brier_score:.4f} vs {champ_ho.brier_score:.4f}, "
                    f"sharpe {ch_metrics.sharpe_ratio:.3f} vs {champ_ho.sharpe_ratio:.3f})."
                )
            else:
                reasons.append(
                    f"Challenger did NOT outperform Champion on holdout "
                    f"(brier {ch_metrics.brier_score:.4f} vs {champ_ho.brier_score:.4f}, "
                    f"acc {ch_metrics.accuracy:.4f} vs {champ_ho.accuracy:.4f}, "
                    f"sharpe {ch_metrics.sharpe_ratio:.3f} vs {champ_ho.sharpe_ratio:.3f}); discarding Challenger."
                )

        if promoted:
            art_path = key_dir / f"{symbol.upper()}_{market_region}_{candidate_tag}.joblib"
            joblib.dump(challenger, art_path)
            sha = _sha256_file(art_path)
            if reg.get("active_champion"):
                reg["previous_champions"].append(reg["active_champion"])
            reg["active_champion"] = {
                "version_tag": candidate_tag,
                "artifact_path": str(art_path),
                "artifact_sha256": sha,
                "model_type": model_type,
                "data_source": data_source,
                "holdout_metrics": asdict(ch_metrics),
                "promoted_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            }
            action = "PROMOTED"
            out_ver, out_path, out_sha = candidate_tag, str(art_path), sha
        else:
            action = "DISCARDED"
            active = reg.get("active_champion") or {}
            out_ver = active.get("version_tag")
            out_path = active.get("artifact_path")
            out_sha = active.get("artifact_sha256")

        decision = PromotionDecision(
            promoted=promoted,
            action=action,
            version_tag=out_ver,
            artifact_path=out_path,
            artifact_sha256=out_sha,
            drift_triggered=drift_triggered,
            drift_report=drift_report,
            champion_metrics=champ_metrics_dict,
            challenger_metrics=asdict(ch_metrics),
            reasons=reasons,
            audit_report_path=str(audit_path),
        )
        reg["audit_history"].append(asdict(decision))
        self._save_registry(market_region, symbol, reg)
        audit_path.write_text(json.dumps(asdict(decision), indent=2), encoding="utf-8")
        return decision

    def rollback(self, market_region: MarketRegion, symbol: str, *, reason: str) -> Dict[str, Any]:
        """1-click rollback to previous Champion artifact & SHA-256."""
        reg = self.load_registry(market_region, symbol)
        prev_list = reg.get("previous_champions", [])
        if not prev_list:
            raise RuntimeError(f"No previous Champion available for rollback ({market_region}/{symbol}).")
        current = reg.get("active_champion")
        restored = prev_list.pop()
        reg["active_champion"] = restored
        event = {
            "event": "ROLLBACK",
            "from_version": current.get("version_tag") if current else None,
            "to_version": restored["version_tag"],
            "reason": reason,
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        }
        reg["audit_history"].append(event)
        self._save_registry(market_region, symbol, reg)
        return event
