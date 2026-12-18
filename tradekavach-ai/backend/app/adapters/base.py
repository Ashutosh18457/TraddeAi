from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, List


@dataclass
class AdapterCapability:
    broker_name: str
    display_name: str
    supports_manual_upload: bool
    supports_official_api: bool
    api_configured: bool
    required_env_vars: List[str]
    notes: str


class BaseBrokerAdapter(ABC):
    """Extensible interface for Indian brokerage data ingestion.

    Every adapter supports manual tradebook/contract-note import out of the box.
    Live API sync is enabled only when official credentials and user consent exist.
    """

    broker_name: str = "generic"

    @abstractmethod
    def get_capability(self) -> AdapterCapability:
        raise NotImplementedError

    @abstractmethod
    def normalize_fill_row(self, raw_row: Dict[str, Any]) -> Dict[str, Any]:
        raise NotImplementedError

    def fetch_authorized_trades(self, access_token: str) -> List[Dict[str, Any]]:
        raise NotImplementedError(
            f"Live API sync for '{self.broker_name}' requires official authorized API credentials "
            "and user OAuth/token consent. Use CSV/Excel upload mode in the interim."
        )
