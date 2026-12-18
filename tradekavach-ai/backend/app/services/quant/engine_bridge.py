"""Bridge connecting TradeKavach AI FastAPI backend to the standalone `amie` quant engine."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence


def _ensure_quant_engine_on_path() -> None:
    """Allow importing the standalone `amie` package from `tradekavach-ai/quant-engine/src`."""
    candidates = [
        Path(__file__).resolve().parents[4] / "quant-engine" / "src",
        Path.cwd().parent / "quant-engine" / "src",
    ]
    for path in candidates:
        resolved = str(path)
        if path.exists() and resolved not in sys.path:
            sys.path.insert(0, resolved)
            break


_ensure_quant_engine_on_path()

from amie.backtest import run_backtest  # noqa: E402
from amie.config import EngineConfig, ModelName, Symbol  # noqa: E402
from amie.data import OHLCValidationError, bars_from_records  # noqa: E402
from amie.models import ModelUnavailableError  # noqa: E402
from amie.risk import DrawdownCircuitBreaker, calculate_atr_position_size  # noqa: E402
from amie.validation import evaluate_model  # noqa: E402

__all__ = [
    "DrawdownCircuitBreaker",
    "EngineConfig",
    "ModelName",
    "ModelUnavailableError",
    "OHLCValidationError",
    "Symbol",
    "bars_from_records",
    "build_engine_config",
    "calculate_atr_position_size",
    "evaluate_model",
    "run_backtest",
    "validate_ohlc_records",
]


def build_engine_config(overrides: Optional[Dict[str, Any]] = None) -> EngineConfig:
    if not overrides:
        return EngineConfig()
    return EngineConfig.model_validate(overrides)


def validate_ohlc_records(records: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    df = bars_from_records(records)
    return {
        "status": "VALID",
        "rows": int(len(df)),
        "first_timestamp": str(df["timestamp"].iloc[0]),
        "last_timestamp": str(df["timestamp"].iloc[-1]),
    }
