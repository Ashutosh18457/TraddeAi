"""Phase 11 Production-Grade ML Training Pipeline.

Implements:
- Separate RandomForestClassifier and XGBClassifier pipelines
- In-fold preprocessing (SimpleImputer + StandardScaler inside Pipeline)
- Expanding walk-forward validation with strict purging + embargo
- Optional in-fold hyperparameter optimization (TimeSeriesSplit)
- Class imbalance handling
- Feature importance extraction
- Independent validation probability calibration (Platt / Isotonic)
- Per-regime evaluation
- Reproducible SHA-256 model versioning
- Strict production readiness gate (never marks PRODUCTION_READY on training success alone)
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, List, Literal, Optional, Tuple

import numpy as np
import pandas as pd

from amie.calibration import CalibrationMethod, ProbabilityCalibrator, evaluate_calibration
from amie.config import EngineConfig, ModelName, Symbol
from amie.data import validate_bars
from amie.features import ADVANCED_FEATURES, FEATURES, build_advanced_dataset, build_dataset
from amie.market_data import DataSourceType, compute_bars_checksum
from amie.regime import detect_regimes, evaluate_regime_performance

FeatureSet = Literal["basic", "advanced"]


def _build_in_fold_pipeline(
    model_name: ModelName,
    *,
    seed: int,
    use_class_weight: bool,
    scale_pos_weight: float = 1.0,
    params: Optional[Dict[str, Any]] = None,
):
    """Build a fresh scikit-learn Pipeline with in-fold preprocessing and classifier."""
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    overrides = dict(params or {})

    if model_name == "random_forest":
        from sklearn.ensemble import RandomForestClassifier

        clf = RandomForestClassifier(
            n_estimators=int(overrides.get("n_estimators", 120)),
            max_depth=int(overrides.get("max_depth", 5)),
            min_samples_leaf=int(overrides.get("min_samples_leaf", 5)),
            class_weight="balanced" if use_class_weight else None,
            random_state=seed,
            n_jobs=1,
        )
    elif model_name == "xgboost":
        from xgboost import XGBClassifier

        clf = XGBClassifier(
            n_estimators=int(overrides.get("n_estimators", 80)),
            max_depth=int(overrides.get("max_depth", 3)),
            learning_rate=float(overrides.get("learning_rate", 0.05)),
            subsample=float(overrides.get("subsample", 0.9)),
            colsample_bytree=float(overrides.get("colsample_bytree", 0.9)),
            scale_pos_weight=scale_pos_weight if use_class_weight else 1.0,
            random_state=seed,
            n_jobs=1,
            eval_metric="logloss",
            tree_method="hist",
        )
    else:
        raise ValueError(f"Unsupported model name: {model_name!r}")

    return Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            ("model", clf),
        ]
    )


def _select_hyperparams_in_fold(
    X_train: pd.DataFrame,
    y_train: pd.Series,
    model_name: ModelName,
    *,
    seed: int,
    use_class_weight: bool,
    scale_pos_weight: float,
) -> Dict[str, Any]:
    """Small deterministic grid search strictly inside a training fold using TimeSeriesSplit."""
    from sklearn.metrics import log_loss
    from sklearn.model_selection import TimeSeriesSplit

    if model_name == "random_forest":
        candidates = [
            {"n_estimators": 100, "max_depth": 4, "min_samples_leaf": 5},
            {"n_estimators": 150, "max_depth": 6, "min_samples_leaf": 4},
        ]
    else:
        candidates = [
            {"n_estimators": 60, "max_depth": 2, "learning_rate": 0.05},
            {"n_estimators": 100, "max_depth": 3, "learning_rate": 0.03},
        ]

    if len(X_train) < 60:
        return candidates[0]

    tscv = TimeSeriesSplit(n_splits=3)
    best_params = candidates[0]
    best_score = float("inf")

    for cand in candidates:
        scores: List[float] = []
        for tr_idx, va_idx in tscv.split(X_train):
            y_tr = y_train.iloc[tr_idx]
            y_va = y_train.iloc[va_idx]
            if y_tr.nunique() < 2 or y_va.nunique() < 2:
                continue
            pipe = _build_in_fold_pipeline(
                model_name,
                seed=seed,
                use_class_weight=use_class_weight,
                scale_pos_weight=scale_pos_weight,
                params=cand,
            )
            pipe.fit(X_train.iloc[tr_idx], y_tr)
            p_va = np.clip(pipe.predict_proba(X_train.iloc[va_idx])[:, 1], 1e-15, 1.0 - 1e-15)
            scores.append(float(log_loss(y_va, p_va, labels=[0, 1])))
        if scores:
            mean_ll = float(np.mean(scores))
            if mean_ll < best_score:
                best_score = mean_ll
                best_params = cand

    return best_params


def assess_production_readiness(
    *,
    source_type: DataSourceType,
    oos_rows: int,
    overall_accuracy: float,
    calibrated_brier: Optional[float],
    calibrated_ece: Optional[float],
    all_leakage_passed: bool,
    has_monitoring: bool = True,
) -> Dict[str, Any]:
    """Strict gate: a model is NEVER marked PRODUCTION_READY merely because training succeeded."""
    blockers: List[str] = []
    if source_type != "REAL_MARKET":
        blockers.append("Trained on SYNTHETIC data (REAL_MARKET data required).")
    if oos_rows < 250:
        blockers.append(f"Insufficient out-of-sample rows ({oos_rows} < 250 required).")
    if not all_leakage_passed:
        blockers.append("One or more walk-forward leakage assertions failed.")
    if overall_accuracy < 0.52:
        blockers.append(f"Out-of-sample accuracy {overall_accuracy:.4f} below 0.52 threshold.")
    if calibrated_brier is None or calibrated_brier > 0.25:
        blockers.append("Calibrated Brier score missing or > 0.25.")
    if calibrated_ece is None or calibrated_ece > 0.08:
        blockers.append("Expected Calibration Error missing or > 0.08.")
    if not has_monitoring:
        blockers.append("Model drift/performance monitoring not enabled.")

    status = "PRODUCTION_READY" if not blockers else ("CANDIDATE" if source_type == "REAL_MARKET" and len(blockers) <= 2 else "RESEARCH_ONLY")
    return {
        "readiness_status": status,
        "is_production_ready": status == "PRODUCTION_READY",
        "blockers": blockers,
    }


def run_training_pipeline(
    bars: pd.DataFrame,
    symbol: Symbol,
    model_name: ModelName,
    cfg: EngineConfig,
    *,
    timeframe: str = "1d",
    source_type: DataSourceType = "SYNTHETIC",
    feature_set: FeatureSet = "advanced",
    calibration_method: CalibrationMethod = "platt",
    embargo: int = 2,
    tune_hyperparams: bool = False,
    use_class_weight: bool = True,
    higher_tf_bars: Optional[pd.DataFrame] = None,
) -> Dict[str, Any]:
    """Execute full leakage-free Phase 11 training, calibration, regime & readiness pipeline."""
    from sklearn.metrics import accuracy_score, log_loss

    df = validate_bars(bars)
    checksum = compute_bars_checksum(df)

    if feature_set == "advanced":
        data = build_advanced_dataset(df, higher_tf_bars=higher_tf_bars)
        feature_cols = list(ADVANCED_FEATURES)
    else:
        data = build_dataset(df)
        feature_cols = list(FEATURES)

    regimes_full = detect_regimes(df)

    first_test_pos = cfg.min_train + cfg.purge_gap + embargo
    predictions: List[pd.DataFrame] = []
    folds: List[Dict[str, Any]] = []
    importances: List[np.ndarray] = []

    for start in range(first_test_pos, len(data), cfg.test_size):
        test = data.iloc[start : start + cfg.test_size]
        if test.empty:
            continue

        test_first_decision = int(test.index[0])
        cutoff = start - cfg.purge_gap - embargo
        train_candidates = data.iloc[: max(0, cutoff)]
        train = train_candidates[train_candidates["label_end"] < test_first_decision - embargo]

        if len(train) < cfg.min_train:
            raise ValueError(
                f"Insufficient purged+embargoed training rows ({len(train)}) for fold at {start}; "
                f"minimum required is {cfg.min_train}."
            )

        max_label_end = int(train["label_end"].max())
        leakage_ok = max_label_end < test_first_decision
        if not leakage_ok:
            raise AssertionError(
                f"Data leakage detected! train label_end={max_label_end} >= test_first_decision={test_first_decision}"
            )

        y_train = train["target"]
        if y_train.nunique() != 2:
            raise ValueError(f"Training fold ending at {int(train.index[-1])} lacks both classes.")

        pos_count = int((y_train == 1).sum())
        neg_count = int((y_train == 0).sum())
        spw = float(neg_count / max(pos_count, 1))

        best_params = (
            _select_hyperparams_in_fold(
                train[feature_cols],
                y_train,
                model_name,
                seed=cfg.seed,
                use_class_weight=use_class_weight,
                scale_pos_weight=spw,
            )
            if tune_hyperparams
            else {}
        )

        # In-fold preprocessing + model fit ONLY on training fold
        pipe = _build_in_fold_pipeline(
            model_name,
            seed=cfg.seed,
            use_class_weight=use_class_weight,
            scale_pos_weight=spw,
            params=best_params,
        )
        pipe.fit(train[feature_cols], y_train)
        raw_proba = pipe.predict_proba(test[feature_cols])[:, 1]

        clf = pipe.named_steps["model"]
        if hasattr(clf, "feature_importances_"):
            importances.append(np.asarray(clf.feature_importances_, dtype=float))

        fold_pred = test.copy()
        fold_pred["raw_probability_up"] = raw_proba
        fold_pred["composite_regime"] = regimes_full.loc[test.index, "composite_regime"].to_numpy()
        fold_pred["trend_regime"] = regimes_full.loc[test.index, "trend_regime"].to_numpy()
        fold_pred["vol_regime"] = regimes_full.loc[test.index, "vol_regime"].to_numpy()
        predictions.append(fold_pred)

        acc = float(accuracy_score(test["target"], raw_proba >= 0.5))
        ll = float(log_loss(test["target"], np.clip(raw_proba, 1e-15, 1.0 - 1e-15), labels=[0, 1]))
        folds.append(
            {
                "fold_index": len(folds),
                "train_rows": int(len(train)),
                "train_last_decision": int(train.index[-1]),
                "train_last_label_end": max_label_end,
                "test_first_decision": test_first_decision,
                "test_rows": int(len(test)),
                "embargo_bars": embargo,
                "leakage_check_passed": leakage_ok,
                "accuracy": round(acc, 6),
                "log_loss": round(ll, 6),
                "selected_params": best_params,
            }
        )

    if not predictions:
        raise ValueError("Not enough bars to produce a purged+embargoed walk-forward fold.")

    oos = pd.concat(predictions)
    y_oos = oos["target"].to_numpy(dtype=int)
    raw_oos = oos["raw_probability_up"].to_numpy(dtype=float)

    # Independent validation split for calibration: first 40% of OOS fits calibrator, last 60% evaluates it
    cal_eval: Dict[str, Any]
    calibrated_eval_proba: Optional[np.ndarray] = None
    cal_brier: Optional[float] = None
    cal_ece: Optional[float] = None
    cal_split = max(20, int(len(oos) * 0.4))

    if len(oos) >= 40 and len(np.unique(y_oos[:cal_split])) == 2 and len(np.unique(y_oos[cal_split:])) == 2:
        calibrator = ProbabilityCalibrator(method=calibration_method)
        calibrator.fit(raw_oos[:cal_split], y_oos[:cal_split])
        calibrated_eval_proba = calibrator.transform(raw_oos[cal_split:])
        cal_eval = evaluate_calibration(
            y_oos[cal_split:],
            raw_oos[cal_split:],
            calibrated_eval_proba,
            method=calibration_method,
        )
        cal_brier = cal_eval["calibrated"]["brier_score"]
        cal_ece = cal_eval["calibrated"]["ece"]
    else:
        cal_eval = evaluate_calibration(y_oos, raw_oos, None, method=calibration_method)

    # Feature importance ranking
    feature_importance: List[Dict[str, Any]] = []
    if importances:
        mean_imp = np.mean(np.vstack(importances), axis=0)
        for name, val in sorted(zip(feature_cols, mean_imp), key=lambda kv: kv[1], reverse=True):
            feature_importance.append({"feature": name, "importance": round(float(val), 6)})

    regime_perf = evaluate_regime_performance(y_oos, raw_oos, oos["composite_regime"])
    overall_acc = float(accuracy_score(y_oos, raw_oos >= 0.5))
    overall_ll = float(log_loss(y_oos, np.clip(raw_oos, 1e-15, 1.0 - 1e-15), labels=[0, 1]))
    all_leak_ok = all(f["leakage_check_passed"] for f in folds)

    version_payload = json.dumps(
        {
            "symbol": symbol,
            "timeframe": timeframe,
            "model": model_name,
            "feature_set": feature_set,
            "calibration_method": calibration_method,
            "embargo": embargo,
            "seed": cfg.seed,
            "dataset_checksum": checksum,
        },
        sort_keys=True,
    ).encode("utf-8")
    model_version = f"{symbol}_{model_name}_{hashlib.sha256(version_payload).hexdigest()[:12]}"

    readiness = assess_production_readiness(
        source_type=source_type,
        oos_rows=len(oos),
        overall_accuracy=overall_acc,
        calibrated_brier=cal_brier,
        calibrated_ece=cal_ece,
        all_leakage_passed=all_leak_ok,
        has_monitoring=True,
    )

    return {
        "model_version": model_version,
        "symbol": symbol,
        "timeframe": timeframe,
        "model": model_name,
        "source_type": source_type,
        "feature_set": feature_set,
        "feature_count": len(feature_cols),
        "calibration_method": calibration_method,
        "embargo": embargo,
        "tune_hyperparams": tune_hyperparams,
        "use_class_weight": use_class_weight,
        "seed": cfg.seed,
        "dataset_checksum": checksum,
        "bars_count": int(len(df)),
        "out_of_sample_rows": int(len(oos)),
        "overall_accuracy": round(overall_acc, 6),
        "overall_log_loss": round(overall_ll, 6),
        "all_leakage_checks_passed": all_leak_ok,
        "folds": folds,
        "calibration": cal_eval,
        "feature_importance": feature_importance,
        "regime_performance": regime_perf,
        "readiness": readiness,
        "predictions_frame": oos,
    }
