"""AMIE Quantitative Research, Model Comparison, Feature Ablation & Artifact Persistence.

Strict rules:
- Identical purged + embargoed expanding walk-forward splits for every model.
- Final untouched holdout slice (default 20%) reserved separately from model selection.
- Never fabricates real-market performance from synthetic fixtures.
- Abstains (`LOW_CONFIDENCE` / `NO_SIGNAL`) instead of forcing weak predictions.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple

import joblib
import numpy as np
import pandas as pd

from amie.backtest_v2 import run_backtest_v2
from amie.calibration import ProbabilityCalibrator, compute_brier_score, compute_log_loss, evaluate_calibration
from amie.config import EngineConfig, Symbol
from amie.data import validate_bars
from amie.features import ADVANCED_FEATURES, build_advanced_dataset
from amie.market_data import DataSourceType, compute_bars_checksum
from amie.regime import detect_regimes, evaluate_regime_performance

ResearchModelName = Literal["logistic_regression", "random_forest", "xgboost", "lightgbm", "ensemble_soft"]

FEATURE_GROUPS: Dict[str, List[str]] = {
    "momentum": ["return_1", "return_5", "momentum_10"],
    "trend_ema": ["ema_20_gap", "ema_50_gap", "ema_200_gap", "htf_trend"],
    "oscillators": ["macd_line", "macd_signal", "macd_hist", "rsi"],
    "volatility": ["atr_fraction", "rolling_vol_20"],
    "regime_adx": ["adx"],
    "bands_vwap_vol": ["bb_pct_b", "bb_width", "vwap_gap", "volume_ratio"],
}


def lightgbm_available() -> bool:
    return importlib.util.find_spec("lightgbm") is not None


def _build_research_pipeline(model_name: ResearchModelName, *, seed: int = 42, scale_pos_weight: float = 1.0):
    from sklearn.ensemble import RandomForestClassifier, VotingClassifier
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler
    from xgboost import XGBClassifier

    def _lr():
        return LogisticRegression(max_iter=1000, class_weight="balanced", random_state=seed)

    def _rf():
        return RandomForestClassifier(
            n_estimators=120,
            max_depth=5,
            min_samples_leaf=5,
            class_weight="balanced",
            random_state=seed,
            n_jobs=1,
        )

    def _xgb():
        return XGBClassifier(
            n_estimators=80,
            max_depth=3,
            learning_rate=0.05,
            subsample=0.9,
            colsample_bytree=0.9,
            scale_pos_weight=scale_pos_weight,
            random_state=seed,
            n_jobs=1,
            eval_metric="logloss",
            tree_method="hist",
        )

    if model_name == "logistic_regression":
        clf = _lr()
    elif model_name == "random_forest":
        clf = _rf()
    elif model_name == "xgboost":
        clf = _xgb()
    elif model_name == "lightgbm":
        if not lightgbm_available():
            raise ImportError("lightgbm is not installed in this environment.")
        from lightgbm import LGBMClassifier

        clf = LGBMClassifier(
            n_estimators=80,
            max_depth=3,
            learning_rate=0.05,
            class_weight="balanced",
            random_state=seed,
            n_jobs=1,
            verbose=-1,
        )
    elif model_name == "ensemble_soft":
        clf = VotingClassifier(
            estimators=[("lr", _lr()), ("rf", _rf()), ("xgb", _xgb())],
            voting="soft",
            weights=[0.35, 0.35, 0.30],
        )
    else:
        raise ValueError(f"Unsupported research model: {model_name!r}")

    return Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            ("model", clf),
        ]
    )


def _walk_forward_oos(
    data: pd.DataFrame,
    regimes: pd.DataFrame,
    feature_cols: List[str],
    model_name: ResearchModelName,
    cfg: EngineConfig,
    *,
    embargo: int = 2,
) -> Tuple[pd.DataFrame, List[Dict[str, Any]], bool]:
    first_test_pos = cfg.min_train + cfg.purge_gap + embargo
    preds: List[pd.DataFrame] = []
    folds: List[Dict[str, Any]] = []
    all_ok = True

    for start in range(first_test_pos, len(data), cfg.test_size):
        test = data.iloc[start : start + cfg.test_size]
        if test.empty:
            continue
        test_first_decision = int(test.index[0])
        cutoff = start - cfg.purge_gap - embargo
        train_cand = data.iloc[: max(0, cutoff)]
        train = train_cand[train_cand["label_end"] < test_first_decision - embargo]
        if len(train) < cfg.min_train or train["target"].nunique() < 2:
            continue

        max_label_end = int(train["label_end"].max())
        leak_ok = max_label_end < test_first_decision
        all_ok = all_ok and leak_ok

        y_tr = train["target"]
        spw = float((y_tr == 0).sum() / max((y_tr == 1).sum(), 1))
        pipe = _build_research_pipeline(model_name, seed=cfg.seed, scale_pos_weight=spw)
        pipe.fit(train[feature_cols], y_tr)
        proba = pipe.predict_proba(test[feature_cols])[:, 1]

        fold_df = test.copy()
        fold_df["raw_probability_up"] = proba
        fold_df["composite_regime"] = regimes.loc[test.index, "composite_regime"].to_numpy()
        preds.append(fold_df)
        folds.append(
            {
                "fold_index": len(folds),
                "train_rows": int(len(train)),
                "test_rows": int(len(test)),
                "leakage_check_passed": leak_ok,
            }
        )

    if not preds:
        raise ValueError(f"Insufficient rows for purged+embargoed walk-forward on {model_name}.")
    return pd.concat(preds), folds, all_ok


def compare_models(
    bars: pd.DataFrame,
    symbol: Symbol,
    cfg: EngineConfig,
    *,
    source_type: DataSourceType = "SYNTHETIC",
    feature_cols: Optional[List[str]] = None,
    holdout_fraction: float = 0.20,
    embargo: int = 2,
) -> Dict[str, Any]:
    """Compare LR, RF, XGB, (LightGBM if available), and Soft Ensemble on identical splits.

    Reserves the final `holdout_fraction` as an untouched test slice evaluated separately.
    """
    from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score

    df = validate_bars(bars)
    cols = list(feature_cols or ADVANCED_FEATURES)
    data = build_advanced_dataset(df)
    regimes = detect_regimes(df)

    # Split selection window vs final untouched holdout
    holdout_size = max(30, int(len(data) * holdout_fraction))
    split_idx = len(data) - holdout_size
    if split_idx < cfg.min_train + cfg.purge_gap + embargo + 20:
        raise ValueError("Not enough bars to maintain both walk-forward selection and untouched holdout.")

    selection_data = data.iloc[:split_idx].copy()
    holdout_data = data.iloc[split_idx:].copy()
    # Enforce purge gap between selection end and holdout start
    max_sel_label_end = int(selection_data["label_end"].max())
    holdout_data = holdout_data[holdout_data.index > max_sel_label_end].copy()

    candidates: List[ResearchModelName] = ["logistic_regression", "random_forest", "xgboost", "ensemble_soft"]
    if lightgbm_available():
        candidates.insert(3, "lightgbm")

    results: List[Dict[str, Any]] = []
    for model_name in candidates:
        oos, folds, leak_ok = _walk_forward_oos(selection_data, regimes, cols, model_name, cfg, embargo=embargo)
        y_true = oos["target"].to_numpy(dtype=int)
        raw_p = oos["raw_probability_up"].to_numpy(dtype=float)
        y_pred = (raw_p >= 0.5).astype(int)

        # Calibration evaluated strictly on independent chronological split of OOS
        cal_split = max(15, int(len(oos) * 0.4))
        cal_info = None
        cal_brier = None
        cal_ece = None
        if len(oos) >= 35 and len(np.unique(y_true[:cal_split])) == 2 and len(np.unique(y_true[cal_split:])) == 2:
            cal = ProbabilityCalibrator(method="platt").fit(raw_p[:cal_split], y_true[:cal_split])
            cal_eval = evaluate_calibration(y_true[cal_split:], raw_p[cal_split:], cal.transform(raw_p[cal_split:]))
            cal_brier = cal_eval["calibrated"]["brier_score"]
            cal_ece = cal_eval["calibrated"]["ece"]
            cal_info = cal_eval

        # Backtest v2 with transaction costs & slippage
        bt = run_backtest_v2(df, oos, symbol, cfg, allow_overlap=False)
        trades = bt["trades"]
        expectancy = float(np.mean([t["net_pnl"] for t in trades])) if trades else 0.0

        # Final untouched holdout fit strictly on selection_data
        spw = float((selection_data["target"] == 0).sum() / max((selection_data["target"] == 1).sum(), 1))
        final_pipe = _build_research_pipeline(model_name, seed=cfg.seed, scale_pos_weight=spw)
        final_pipe.fit(selection_data[cols], selection_data["target"])
        hold_p = final_pipe.predict_proba(holdout_data[cols])[:, 1]
        y_hold = holdout_data["target"].to_numpy(dtype=int)

        results.append(
            {
                "model": model_name,
                "wf_oos_rows": int(len(oos)),
                "wf_folds": len(folds),
                "all_leakage_checks_passed": leak_ok,
                "wf_accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
                "wf_precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
                "wf_recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
                "wf_f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
                "wf_log_loss": round(compute_log_loss(y_true, raw_p), 4),
                "wf_raw_brier": round(compute_brier_score(y_true, raw_p), 4),
                "wf_cal_brier": cal_brier,
                "wf_cal_ece": cal_ece,
                "holdout_rows": int(len(holdout_data)),
                "holdout_accuracy": round(float(accuracy_score(y_hold, hold_p >= 0.5)), 4),
                "holdout_log_loss": round(compute_log_loss(y_hold, hold_p), 4),
                "holdout_brier": round(compute_brier_score(y_hold, hold_p), 4),
                "bt_trades": bt["metrics"]["trade_count"],
                "bt_return_pct": round(bt["metrics"]["return_fraction"] * 100.0, 2),
                "bt_profit_factor": bt["metrics"]["profit_factor"],
                "bt_expectancy": round(expectancy, 2),
                "bt_max_dd_pct": round(bt["metrics"]["max_drawdown"] * 100.0, 2),
                "bt_total_costs": bt["metrics"]["total_costs"],
                "regime_performance": evaluate_regime_performance(y_true, raw_p, oos["composite_regime"]),
                "calibration": cal_info,
            }
        )

    # Select by lowest combined OOS log loss + Brier (stability over raw accuracy)
    ranked = sorted(results, key=lambda r: (r["wf_log_loss"], r["wf_raw_brier"]))
    return {
        "symbol": symbol,
        "source_type": source_type,
        "dataset_checksum": compute_bars_checksum(df),
        "lightgbm_available": lightgbm_available(),
        "selection_rows": int(len(selection_data)),
        "untouched_holdout_rows": int(len(holdout_data)),
        "selected_model": ranked[0]["model"],
        "selection_criterion": "Lowest walk-forward OOS log_loss (tie-breaker: raw Brier score) — not raw accuracy.",
        "models": ranked,
        "warning": (
            "REAL_MARKET evaluation."
            if source_type == "REAL_MARKET"
            else "SYNTHETIC pipeline fixture — real-world predictive performance remains UNVERIFIED."
        ),
    }


def run_feature_ablation(
    bars: pd.DataFrame,
    cfg: EngineConfig,
    *,
    model_name: ResearchModelName = "random_forest",
    embargo: int = 2,
) -> List[Dict[str, Any]]:
    """Measure incremental OOS log-loss contribution by dropping one feature group at a time."""
    df = validate_bars(bars)
    data = build_advanced_dataset(df)
    regimes = detect_regimes(df)

    base_oos, _, _ = _walk_forward_oos(data, regimes, list(ADVANCED_FEATURES), model_name, cfg, embargo=embargo)
    base_ll = compute_log_loss(base_oos["target"].to_numpy(), base_oos["raw_probability_up"].to_numpy())
    base_brier = compute_brier_score(base_oos["target"].to_numpy(), base_oos["raw_probability_up"].to_numpy())

    report: List[Dict[str, Any]] = [
        {"group_removed": "NONE (ALL_18_FEATURES)", "features_used": len(ADVANCED_FEATURES), "log_loss": round(base_ll, 4), "brier": round(base_brier, 4), "delta_log_loss": 0.0}
    ]
    for grp, grp_cols in FEATURE_GROUPS.items():
        subset = [c for c in ADVANCED_FEATURES if c not in grp_cols]
        oos, _, _ = _walk_forward_oos(data, regimes, subset, model_name, cfg, embargo=embargo)
        ll = compute_log_loss(oos["target"].to_numpy(), oos["raw_probability_up"].to_numpy())
        br = compute_brier_score(oos["target"].to_numpy(), oos["raw_probability_up"].to_numpy())
        # Positive delta => removing group HURT log loss (so group helps)
        report.append(
            {
                "group_removed": grp,
                "features_used": len(subset),
                "log_loss": round(ll, 4),
                "brier": round(br, 4),
                "delta_log_loss": round(ll - base_ll, 4),
                "verdict": "HELPFUL" if (ll - base_ll) > 0.002 else ("HARMFUL_OR_NOISY" if (ll - base_ll) < -0.002 else "NEUTRAL"),
            }
        )
    return report


def save_model_artifact(pipeline: Any, directory: str | Path, metadata: Dict[str, Any]) -> Dict[str, str]:
    """Persist fitted sklearn Pipeline with SHA-256 integrity checksum + metadata sidecar."""
    dest_dir = Path(directory)
    dest_dir.mkdir(parents=True, exist_ok=True)
    version = str(metadata["model_version"])
    bin_path = dest_dir / f"{version}.joblib"
    meta_path = dest_dir / f"{version}.meta.json"

    joblib.dump(pipeline, bin_path)
    checksum = hashlib.sha256(bin_path.read_bytes()).hexdigest()
    meta_payload = {**metadata, "artifact_path": str(bin_path), "artifact_sha256": checksum}
    meta_path.write_text(json.dumps(meta_payload, indent=2), encoding="utf-8")
    return {"artifact_path": str(bin_path), "meta_path": str(meta_path), "sha256": checksum}


def load_model_artifact(bin_path: str | Path, expected_sha256: Optional[str] = None) -> Any:
    """Load persisted model artifact while verifying SHA-256 checksum if provided."""
    path = Path(bin_path)
    if not path.exists():
        raise FileNotFoundError(f"Model artifact not found: {path}")
    if expected_sha256 is not None:
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != expected_sha256:
            raise ValueError(f"Model artifact checksum mismatch: expected {expected_sha256}, got {actual}")
    return joblib.load(path)


def format_research_prediction(
    *,
    probability_up: float,
    market_regime: str,
    expected_volatility: float,
    model_version: str,
    data_timestamp: str,
    is_calibrated: bool,
    confidence_threshold: float = 0.56,
) -> Dict[str, Any]:
    """Emit structured BULLISH / BEARISH / NEUTRAL / LOW_CONFIDENCE / NO_SIGNAL output."""
    if not np.isfinite(probability_up) or not 0.0 <= probability_up <= 1.0:
        return {
            "prediction": "NO_SIGNAL",
            "probability_up": None,
            "calibrated": False,
            "market_regime": market_regime,
            "expected_volatility": expected_volatility,
            "risk_classification": "UNKNOWN",
            "model_version": model_version,
            "data_timestamp": data_timestamp,
            "validity_conditions": ["Invalid probability input — abstaining."],
        }

    risk_cls = "HIGH" if expected_volatility >= 0.02 else ("MEDIUM" if expected_volatility >= 0.01 else "LOW")
    conditions = [
        f"Valid for next completed bar after {data_timestamp}.",
        "Paper-research signal only — NOT live trading advice.",
    ]

    if not is_calibrated:
        pred = "LOW_CONFIDENCE"
        conditions.append("Probability is uncalibrated — do not treat as verified confidence.")
    elif probability_up >= confidence_threshold:
        pred = "BULLISH"
    elif probability_up <= (1.0 - confidence_threshold):
        pred = "BEARISH"
    else:
        pred = "NEUTRAL"
        conditions.append(f"Edge below threshold ({confidence_threshold:.2f}).")

    return {
        "prediction": pred,
        "probability_up": round(float(probability_up), 6),
        "calibrated": is_calibrated,
        "market_regime": market_regime,
        "expected_volatility": round(float(expected_volatility), 6),
        "risk_classification": risk_cls,
        "model_version": model_version,
        "data_timestamp": data_timestamp,
        "validity_conditions": conditions,
    }
