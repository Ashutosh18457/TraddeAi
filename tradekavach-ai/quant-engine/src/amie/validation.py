"""Purged expanding walk-forward validation with strict anti-data-leakage assertions."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd

from amie.config import EngineConfig, ModelName, Symbol
from amie.data import validate_bars
from amie.features import FEATURES, build_dataset
from amie.models import build_classifier


def walk_forward_validate(
    bars: pd.DataFrame,
    model_name: ModelName,
    cfg: EngineConfig,
) -> Tuple[pd.DataFrame, List[Dict[str, Any]]]:
    """Run purged expanding walk-forward validation.

    Enforces `train.label_end.max() < test.index[0]` on EVERY fold so zero future
    information can ever leak from training labels into test decisions.
    """
    from sklearn.metrics import accuracy_score, log_loss

    df = validate_bars(bars)
    data = build_dataset(df)
    predictions: List[pd.DataFrame] = []
    folds: List[Dict[str, Any]] = []

    first_test_pos = cfg.min_train + cfg.purge_gap
    for start in range(first_test_pos, len(data), cfg.test_size):
        test = data.iloc[start : start + cfg.test_size]
        if test.empty:
            continue

        test_first_decision = int(test.index[0])
        train_candidates = data.iloc[: start - cfg.purge_gap]
        train = train_candidates[train_candidates["label_end"] < test_first_decision]

        if len(train) < cfg.min_train:
            raise ValueError(
                f"Insufficient purged training rows ({len(train)}) for fold starting at {start}; "
                f"minimum required is {cfg.min_train}."
            )

        max_label_end = int(train["label_end"].max())
        if max_label_end >= test_first_decision:
            raise AssertionError(
                f"Data leakage detected! train label_end={max_label_end} >= test first decision={test_first_decision}"
            )

        if train["target"].nunique() != 2:
            raise ValueError(
                f"Training fold ending at {int(train.index[-1])} must contain both direction classes (0 and 1)."
            )

        model = build_classifier(model_name, seed=cfg.seed)
        model.fit(train[FEATURES], train["target"])
        proba_up = model.predict_proba(test[FEATURES])[:, 1]

        fold_pred = test.copy()
        fold_pred["probability_up"] = proba_up
        predictions.append(fold_pred)

        acc = float(accuracy_score(test["target"], proba_up >= 0.5))
        ll = float(log_loss(test["target"], np.clip(proba_up, 1e-15, 1.0 - 1e-15), labels=[0, 1]))
        folds.append(
            {
                "fold_index": len(folds),
                "train_rows": int(len(train)),
                "train_last_decision": int(train.index[-1]),
                "train_last_label_end": max_label_end,
                "test_first_decision": test_first_decision,
                "test_rows": int(len(test)),
                "leakage_check_passed": max_label_end < test_first_decision,
                "accuracy": round(acc, 6),
                "log_loss": round(ll, 6),
            }
        )

    if not predictions:
        raise ValueError(
            "Not enough bars to produce a single purged walk-forward fold. "
            f"Need at least min_train ({cfg.min_train}) + purge_gap ({cfg.purge_gap}) + warm-up rows."
        )

    return pd.concat(predictions), folds


def evaluate_model(
    bars: pd.DataFrame,
    symbol: Symbol,
    model_name: ModelName,
    cfg: EngineConfig,
) -> Dict[str, Any]:
    """Produce a standalone out-of-sample evaluation report for one symbol and one model."""
    from sklearn.metrics import accuracy_score, log_loss

    df = validate_bars(bars)
    predictions, folds = walk_forward_validate(df, model_name, cfg)
    proba = predictions["probability_up"].to_numpy(dtype=float)
    y_true = predictions["target"].to_numpy(dtype=int)

    overall_accuracy = float(accuracy_score(y_true, proba >= 0.5))
    overall_log_loss = float(log_loss(y_true, np.clip(proba, 1e-15, 1.0 - 1e-15), labels=[0, 1]))

    return {
        "symbol": symbol,
        "model": model_name,
        "mode": "paper",
        "seed": cfg.seed,
        "bars_count": int(len(df)),
        "out_of_sample_rows": int(len(predictions)),
        "overall_accuracy": round(overall_accuracy, 6),
        "overall_log_loss": round(overall_log_loss, 6),
        "all_leakage_checks_passed": all(f["leakage_check_passed"] for f in folds),
        "folds": folds,
        "disclaimer": (
            "Paper-trading research evaluation only. Uncalibrated probabilities. "
            "No live orders, stock tips, or profit guarantees."
        ),
    }
