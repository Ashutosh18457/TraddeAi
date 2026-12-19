"""Strict paper-only configuration schema for the Quantitative Intelligence Engine."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

Symbol = Literal[
    "EURUSD",
    "NIFTY50",
    "BANKNIFTY",
    "SPX",
    "NDX",
    "DXY",
    "RELIANCE",
    "HDFCBANK",
    "ICICIBANK",
    "INFY",
    "TCS",
    "ITC",
    "SBIN",
    "TATAMOTORS",
]
ModelName = Literal["random_forest", "xgboost"]
AssetClass = Literal["FX", "INDEX", "EQUITY"]


class InstrumentConfig(BaseModel):
    """Symbol-agnostic transaction cost and asset metadata."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    asset_class: AssetClass
    quote_currency: str = Field(min_length=3, max_length=6)
    spread_bps: float = Field(ge=0.0, le=500.0)
    slippage_bps: float = Field(ge=0.0, le=500.0)
    commission_bps: float = Field(ge=0.0, le=500.0)

    @property
    def total_per_side_bps(self) -> float:
        return self.spread_bps + self.slippage_bps + self.commission_bps

    @property
    def total_per_side_rate(self) -> float:
        return self.total_per_side_bps / 10_000.0


def _default_instruments() -> Dict[str, InstrumentConfig]:
    return {
        "EURUSD": InstrumentConfig(
            asset_class="FX",
            quote_currency="USD",
            spread_bps=0.6,
            slippage_bps=0.2,
            commission_bps=0.2,
        ),
        "NIFTY50": InstrumentConfig(
            asset_class="INDEX",
            quote_currency="INR",
            spread_bps=1.0,
            slippage_bps=1.0,
            commission_bps=1.0,
        ),
    }


class EngineConfig(BaseModel):
    """Validated, immutable engine settings. Live trading mode is strictly rejected."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    mode: Literal["paper"] = "paper"
    initial_equity: float = Field(default=100_000.0, gt=0.0)
    min_train: int = Field(default=100, ge=25)
    test_size: int = Field(default=50, ge=10)
    purge_gap: int = Field(default=2, ge=2)
    confidence: float = Field(default=0.55, ge=0.5, le=1.0)
    risk_fraction: float = Field(default=0.005, gt=0.0, le=0.25)
    max_exposure: float = Field(default=1.0, gt=0.0, le=5.0)
    max_drawdown: float = Field(default=0.10, gt=0.0, lt=1.0)
    eurusd_cost_bps: float = Field(default=1.0, ge=0.0, le=500.0)
    nifty50_cost_bps: float = Field(default=3.0, ge=0.0, le=500.0)
    seed: int = Field(default=42, ge=0)
    instruments: Dict[str, InstrumentConfig] = Field(default_factory=_default_instruments)

    @field_validator("mode", mode="before")
    @classmethod
    def reject_live_mode(cls, value: object) -> str:
        if value != "paper":
            raise ValueError(
                f"Invalid mode {value!r}. Only 'paper' mode is permitted; live trading is strictly disabled."
            )
        return "paper"

    def cost_bps(self, symbol: Symbol) -> float:
        """Return configured per-side cost in basis points for the instrument."""
        if symbol in {"EURUSD", "SPX", "NDX", "DXY"}:
            return self.eurusd_cost_bps
        if symbol in {
            "NIFTY50",
            "BANKNIFTY",
            "RELIANCE",
            "HDFCBANK",
            "ICICIBANK",
            "INFY",
            "TCS",
            "ITC",
            "SBIN",
            "TATAMOTORS",
        }:
            return self.nifty50_cost_bps
        raise ValueError(f"Unsupported symbol: {symbol}")

    def cost_rate(self, symbol: Symbol) -> float:
        """Return configured per-side cost as a decimal rate."""
        return self.cost_bps(symbol) / 10_000.0

    def instrument_breakdown(self, symbol: Symbol) -> Dict[str, float | str]:
        """Return spread/slippage/commission breakdown scaled to match configured bps."""
        cfg = self.instruments.get(symbol)
        configured_bps = self.cost_bps(symbol)
        if cfg is None or cfg.total_per_side_bps == 0.0:
            return {
                "symbol": symbol,
                "asset_class": cfg.asset_class if cfg else "UNKNOWN",
                "quote_currency": cfg.quote_currency if cfg else "USD",
                "spread_bps": configured_bps,
                "slippage_bps": 0.0,
                "commission_bps": 0.0,
                "total_per_side_bps": configured_bps,
            }
        scale = configured_bps / cfg.total_per_side_bps
        return {
            "symbol": symbol,
            "asset_class": cfg.asset_class,
            "quote_currency": cfg.quote_currency,
            "spread_bps": round(cfg.spread_bps * scale, 6),
            "slippage_bps": round(cfg.slippage_bps * scale, 6),
            "commission_bps": round(cfg.commission_bps * scale, 6),
            "total_per_side_bps": configured_bps,
        }


def load_config(path: Optional[str | Path] = None) -> EngineConfig:
    """Load and strictly validate EngineConfig from JSON (defaults to configs/default.json)."""
    if path is None:
        return EngineConfig()
    cfg_path = Path(path)
    if not cfg_path.exists():
        raise FileNotFoundError(f"Configuration file not found: {cfg_path}")
    raw = json.loads(cfg_path.read_text(encoding="utf-8"))
    return EngineConfig.model_validate(raw)
