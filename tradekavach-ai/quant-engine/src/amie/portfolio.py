"""Portfolio Optimization Engine (scipy.optimize): Inverse-Volatility, Risk Parity & Min-Variance."""

from __future__ import annotations

from typing import Any, Dict, Literal

import numpy as np
import pandas as pd
from scipy.optimize import minimize

AllocationMethod = Literal["inverse_volatility", "risk_parity", "min_variance"]


def optimize_portfolio(
    returns_df: pd.DataFrame,
    *,
    method: AllocationMethod = "risk_parity",
    max_weight: float = 1.0,
) -> Dict[str, Any]:
    """Compute long-only, fully invested portfolio weights with diversification diagnostics."""
    if not isinstance(returns_df, pd.DataFrame) or returns_df.shape[1] < 2:
        raise ValueError("returns_df must contain at least 2 asset columns.")
    clean = returns_df.dropna()
    if len(clean) < 20:
        raise ValueError("Need at least 20 aligned return observations for portfolio optimization.")
    if not (0.0 < max_weight <= 1.0) or max_weight * clean.shape[1] < 1.0:
        raise ValueError("max_weight must allow weights to sum to 1.0.")

    assets = list(clean.columns)
    n = len(assets)
    cov = clean.cov().to_numpy(dtype=float)
    vols = np.sqrt(np.maximum(np.diag(cov), 1e-12))

    if method == "inverse_volatility":
        raw = 1.0 / vols
        w = raw / np.sum(raw)
        w = np.minimum(w, max_weight)
        w = w / np.sum(w)
    elif method == "min_variance":
        res = minimize(
            lambda x: float(x @ cov @ x),
            x0=np.ones(n) / n,
            method="SLSQP",
            bounds=[(0.0, max_weight)] * n,
            constraints={"type": "eq", "fun": lambda x: float(np.sum(x) - 1.0)},
        )
        if not res.success:
            raise RuntimeError(f"min_variance optimization failed: {res.message}")
        w = np.asarray(res.x, dtype=float)
    elif method == "risk_parity":
        def _rp_obj(x: np.ndarray) -> float:
            port_var = float(x @ cov @ x)
            if port_var <= 0.0:
                return 0.0
            mrc = cov @ x
            rc = x * mrc
            target = port_var / n
            return float(np.sum((rc - target) ** 2))

        res = minimize(
            _rp_obj,
            x0=np.ones(n) / n,
            method="SLSQP",
            bounds=[(1e-4, max_weight)] * n,
            constraints={"type": "eq", "fun": lambda x: float(np.sum(x) - 1.0)},
        )
        if not res.success:
            raise RuntimeError(f"risk_parity optimization failed: {res.message}")
        w = np.asarray(res.x, dtype=float)
    else:
        raise ValueError(f"Unsupported allocation method: {method!r}")

    port_vol = float(np.sqrt(max(w @ cov @ w, 1e-12)))
    weighted_vol = float(np.sum(w * vols))
    div_ratio = float(weighted_vol / port_vol) if port_vol > 0 else 1.0

    return {
        "method": method,
        "weights": {a: round(float(wt), 6) for a, wt in zip(assets, w)},
        "portfolio_daily_volatility": round(port_vol, 6),
        "portfolio_annual_volatility": round(port_vol * np.sqrt(252.0), 6),
        "diversification_ratio": round(div_ratio, 4),
        "max_weight_used": round(float(np.max(w)), 6),
    }
