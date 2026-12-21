"""Leak-free 12-bar causal sequence forecaster for next-close price & out-of-sample MAE.

Inspired by sliding-window OHLC forecasting (lookback=12), but strictly avoids
global MinMaxScaler leakage and raw-price R^2 illusions by predicting causal
returns with in-sample-only scaling and reporting out-of-sample price MAE.
"""

from __future__ import annotations

from typing import Dict

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from amie.data import validate_bars


def forecast_next_close_window(
    bars: pd.DataFrame,
    *,
    window: int = 12,
    eval_tail: int = 40,
) -> Dict[str, float | int]:
    """Predict next-bar close price and out-of-sample MAE using a causal `window`-bar sequence."""
    df = validate_bars(bars, min_bars=max(window + eval_tail + 20, 80))
    close = df["close"].astype(float)
    high = df["high"].astype(float)
    low = df["low"].astype(float)
    open_p = df["open"].astype(float)

    ret_1 = close.pct_change().fillna(0.0)
    hl_range = ((high - low) / close.replace(0.0, np.nan)).fillna(0.0)
    oc_body = ((close - open_p) / open_p.replace(0.0, np.nan)).fillna(0.0)

    feature_cols: Dict[str, pd.Series] = {}
    for lag in range(window):
        feature_cols[f"ret_lag_{lag}"] = ret_1.shift(lag)
        feature_cols[f"range_lag_{lag}"] = hl_range.shift(lag)
        feature_cols[f"body_lag_{lag}"] = oc_body.shift(lag)

    X_all = pd.DataFrame(feature_cols, index=df.index)
    y_ret = close.shift(-1) / close - 1.0

    valid_mask = X_all.notna().all(axis=1) & y_ret.notna()
    X_valid = X_all.loc[valid_mask]
    y_valid = y_ret.loc[valid_mask]
    close_valid = close.loc[valid_mask]
    next_close_actual = close.shift(-1).loc[valid_mask]

    split_idx = max(len(X_valid) - eval_tail, 30)
    X_tr, y_tr = X_valid.iloc[:split_idx], y_valid.iloc[:split_idx]
    X_te = X_valid.iloc[split_idx:]
    close_te = close_valid.iloc[split_idx:]
    actual_te = next_close_actual.iloc[split_idx:]

    pipe = Pipeline([("scaler", StandardScaler()), ("reg", Ridge(alpha=5.0))])
    pipe.fit(X_tr, y_tr)

    pred_ret_te = np.clip(pipe.predict(X_te), -0.10, 0.10)
    pred_close_te = close_te.to_numpy(dtype=float) * (1.0 + pred_ret_te)
    oos_mae = float(np.mean(np.abs(actual_te.to_numpy(dtype=float) - pred_close_te)))

    # Refit on all labeled rows and forecast from the latest completed `window` bars
    pipe.fit(X_valid, y_valid)
    latest_features = X_all.iloc[[-1]]
    next_ret = float(np.clip(pipe.predict(latest_features)[0], -0.10, 0.10))
    last_close = float(close.iloc[-1])
    pred_next_close = last_close * (1.0 + next_ret)

    return {
        "lookback_window": int(window),
        "last_close": round(last_close, 4),
        "predicted_next_close": round(pred_next_close, 4),
        "expected_move_pct": round(next_ret * 100.0, 3),
        "oos_mae": round(oos_mae, 4),
    }
