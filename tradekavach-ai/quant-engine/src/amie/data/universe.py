"""Multi-market universe configuration and deterministic symbol categorization."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Literal, Optional

MarketRegion = Literal["INDIA", "GLOBAL"]
ExchangeName = Literal["NSE", "BSE", "NASDAQ", "NYSE", "FOREX"]
CurrencyCode = Literal["INR", "USD"]

_DEFAULT_UNIVERSE_PATH = Path(__file__).resolve().parents[3] / "configs" / "universe.json"

_TIMEZONE_ALIAS_MAP: Dict[str, str] = {
    "IST": "Asia/Kolkata",
    "Asia/Kolkata": "Asia/Kolkata",
    "EST": "America/New_York",
    "America/New_York": "America/New_York",
    "UTC": "UTC",
}

_TIMEZONE_LABEL_MAP: Dict[str, str] = {
    "Asia/Kolkata": "IST",
    "IST": "IST",
    "America/New_York": "EST",
    "EST": "EST",
    "UTC": "UTC",
}


@dataclass(frozen=True)
class UniverseSymbolConfig:
    symbol: str
    market_region: MarketRegion
    exchange: ExchangeName
    timezone: str
    timezone_label: str
    currency: CurrencyCode
    asset_class: str
    data_source: str = "REAL_MARKET"
    cost_bps: float = 1.0


def load_universe(path: Optional[str | Path] = None) -> Dict[str, UniverseSymbolConfig]:
    """Load liquid multi-market universe from `configs/universe.json`."""
    cfg_path = Path(path) if path is not None else _DEFAULT_UNIVERSE_PATH
    raw = json.loads(cfg_path.read_text(encoding="utf-8"))
    out: Dict[str, UniverseSymbolConfig] = {}

    for region_key, region_cfg in raw.get("regions", {}).items():
        region: MarketRegion = "INDIA" if region_key.upper() == "INDIA" else "GLOBAL"
        default_exchange: ExchangeName = region_cfg.get("exchange", "NSE" if region == "INDIA" else "NASDAQ")
        default_tz = str(region_cfg.get("timezone", "Asia/Kolkata" if region == "INDIA" else "UTC"))
        default_tz_label = str(region_cfg.get("timezone_label", _TIMEZONE_LABEL_MAP.get(default_tz, "UTC")))
        default_currency: CurrencyCode = region_cfg.get("currency", "INR" if region == "INDIA" else "USD")
        default_cost = float(region_cfg.get("cost_bps", 3.0 if region == "INDIA" else 1.0))

        for item in region_cfg.get("symbols", []):
            sym = str(item["symbol"]).strip().upper()
            tz = str(item.get("timezone", default_tz))
            tz_label = str(item.get("timezone_label", _TIMEZONE_LABEL_MAP.get(tz, default_tz_label)))
            out[sym] = UniverseSymbolConfig(
                symbol=sym,
                market_region=region,
                exchange=item.get("exchange", default_exchange),
                timezone=_TIMEZONE_ALIAS_MAP.get(tz, tz),
                timezone_label=tz_label,
                currency=item.get("currency", default_currency),
                asset_class=str(item.get("asset_class", "INDEX")),
                data_source=str(item.get("data_source", "REAL_MARKET")),
                cost_bps=float(item.get("cost_bps", default_cost)),
            )
    return out


def list_universe_symbols(region: Optional[MarketRegion] = None, path: Optional[str | Path] = None) -> List[UniverseSymbolConfig]:
    """Return universe symbols optionally filtered by `INDIA` or `GLOBAL`."""
    universe = load_universe(path)
    items = list(universe.values())
    if region is not None:
        items = [u for u in items if u.market_region == region]
    return items


def categorize_symbol(symbol: str, path: Optional[str | Path] = None) -> UniverseSymbolConfig:
    """Resolve `market_region`, `exchange`, `timezone`, and `currency` for a symbol."""
    sym = symbol.strip().upper()
    universe = load_universe(path)
    if sym in universe:
        return universe[sym]

    # Deterministic fallback categorization for unknown symbols
    if sym.endswith(".NS") or sym.endswith(".BO") or sym in {"NIFTY50", "BANKNIFTY"}:
        ex: ExchangeName = "BSE" if sym.endswith(".BO") else "NSE"
        return UniverseSymbolConfig(
            symbol=sym,
            market_region="INDIA",
            exchange=ex,
            timezone="Asia/Kolkata",
            timezone_label="IST",
            currency="INR",
            asset_class="EQUITY",
            data_source="REAL_MARKET",
            cost_bps=3.0,
        )
    if sym in {"EURUSD", "DXY", "GBPUSD", "USDJPY"}:
        return UniverseSymbolConfig(
            symbol=sym,
            market_region="GLOBAL",
            exchange="FOREX",
            timezone="UTC",
            timezone_label="UTC",
            currency="USD",
            asset_class="FX",
            data_source="REAL_MARKET",
            cost_bps=1.0,
        )
    return UniverseSymbolConfig(
        symbol=sym,
        market_region="GLOBAL",
        exchange="NASDAQ",
        timezone="America/New_York",
        timezone_label="EST",
        currency="USD",
        asset_class="EQUITY",
        data_source="REAL_MARKET",
        cost_bps=1.0,
    )
