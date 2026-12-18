import os
from dataclasses import dataclass
from typing import List


@dataclass(frozen=True)
class MarketDataProviderStatus:
    provider_id: str
    display_name: str
    data_mode: str  # MANUAL | LIVE | DELAYED | HISTORICAL
    configured: bool
    required_env_vars: List[str]
    notes: str


class OptionsMarketDataAdapter:
    """Provider-independent market data capability registry for OptionLens AI.

    Never scrapes restricted sources, never fabricates live prices, and operates
    fully in manual-input mode when external feeds are unconfigured.
    """

    def list_providers(self) -> List[MarketDataProviderStatus]:
        return [
            MarketDataProviderStatus(
                provider_id="manual",
                display_name="Manual User Input",
                data_mode="MANUAL",
                configured=True,
                required_env_vars=[],
                notes="Always available. User inputs spot, strike, expiry, and IV/option price explicitly.",
            ),
            MarketDataProviderStatus(
                provider_id="zerodha_kite",
                display_name="Zerodha Kite Market Feed",
                data_mode="LIVE",
                configured=bool(os.getenv("ZERODHA_API_KEY") and os.getenv("ZERODHA_API_SECRET")),
                required_env_vars=["ZERODHA_API_KEY", "ZERODHA_API_SECRET"],
                notes="Requires authorized Kite Connect subscription and user OAuth session.",
            ),
            MarketDataProviderStatus(
                provider_id="angelone_smartapi",
                display_name="Angel One SmartAPI Market Feed",
                data_mode="LIVE",
                configured=bool(os.getenv("ANGELONE_API_KEY")),
                required_env_vars=["ANGELONE_API_KEY"],
                notes="Requires authorized SmartAPI developer credentials.",
            ),
            MarketDataProviderStatus(
                provider_id="upstox_v2",
                display_name="Upstox Authorized Market Quote",
                data_mode="LIVE",
                configured=bool(os.getenv("UPSTOX_CLIENT_ID") and os.getenv("UPSTOX_CLIENT_SECRET")),
                required_env_vars=["UPSTOX_CLIENT_ID", "UPSTOX_CLIENT_SECRET"],
                notes="Requires authorized Upstox OAuth2 credentials.",
            ),
        ]


options_market_adapter = OptionsMarketDataAdapter()
