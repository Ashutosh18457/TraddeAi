import os
from typing import Any, Dict

from app.adapters.base import AdapterCapability, BaseBrokerAdapter


class AngelOneAdapter(BaseBrokerAdapter):
    broker_name = "angelone"

    def get_capability(self) -> AdapterCapability:
        configured = bool(os.getenv("ANGELONE_API_KEY"))
        return AdapterCapability(
            broker_name=self.broker_name,
            display_name="Angel One",
            supports_manual_upload=True,
            supports_official_api=True,
            api_configured=configured,
            required_env_vars=["ANGELONE_API_KEY"],
            notes="Supports Angel One tradebook CSV/Excel imports and SmartAPI OAuth when ANGELONE_API_KEY is configured.",
        )

    def normalize_fill_row(self, raw_row: Dict[str, Any]) -> Dict[str, Any]:
        return {**raw_row, "broker_name": self.broker_name}


class ZerodhaAdapter(BaseBrokerAdapter):
    broker_name = "zerodha"

    def get_capability(self) -> AdapterCapability:
        configured = bool(os.getenv("ZERODHA_API_KEY") and os.getenv("ZERODHA_API_SECRET"))
        return AdapterCapability(
            broker_name=self.broker_name,
            display_name="Zerodha",
            supports_manual_upload=True,
            supports_official_api=True,
            api_configured=configured,
            required_env_vars=["ZERODHA_API_KEY", "ZERODHA_API_SECRET"],
            notes="Supports Console tradebook CSV/Excel uploads and Kite Connect when official credentials are configured.",
        )

    def normalize_fill_row(self, raw_row: Dict[str, Any]) -> Dict[str, Any]:
        return {**raw_row, "broker_name": self.broker_name}


class UpstoxAdapter(BaseBrokerAdapter):
    broker_name = "upstox"

    def get_capability(self) -> AdapterCapability:
        configured = bool(os.getenv("UPSTOX_CLIENT_ID") and os.getenv("UPSTOX_CLIENT_SECRET"))
        return AdapterCapability(
            broker_name=self.broker_name,
            display_name="Upstox",
            supports_manual_upload=True,
            supports_official_api=True,
            api_configured=configured,
            required_env_vars=["UPSTOX_CLIENT_ID", "UPSTOX_CLIENT_SECRET"],
            notes="Supports Upstox statement uploads and official OAuth2 API when client credentials are configured.",
        )

    def normalize_fill_row(self, raw_row: Dict[str, Any]) -> Dict[str, Any]:
        return {**raw_row, "broker_name": self.broker_name}


class GrowwAdapter(BaseBrokerAdapter):
    broker_name = "groww"

    def get_capability(self) -> AdapterCapability:
        configured = bool(os.getenv("GROWW_API_TOKEN"))
        return AdapterCapability(
            broker_name=self.broker_name,
            display_name="Groww",
            supports_manual_upload=True,
            supports_official_api=False,
            api_configured=configured,
            required_env_vars=["GROWW_API_TOKEN"],
            notes="Operates via manual Groww tradebook/order-history CSV & Excel uploads unless an authorized official API interface is enabled.",
        )

    def normalize_fill_row(self, raw_row: Dict[str, Any]) -> Dict[str, Any]:
        return {**raw_row, "broker_name": self.broker_name}


ADAPTER_REGISTRY: Dict[str, BaseBrokerAdapter] = {
    "angelone": AngelOneAdapter(),
    "zerodha": ZerodhaAdapter(),
    "upstox": UpstoxAdapter(),
    "groww": GrowwAdapter(),
}


def list_broker_capabilities() -> list[AdapterCapability]:
    return [adapter.get_capability() for adapter in ADAPTER_REGISTRY.values()]
