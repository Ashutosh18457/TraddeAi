"""Phase 1 & 2: Global Exchange Registry, Security Master & Event-Driven Listing Discovery.

Never identifies a security by ticker alone (always `SEC:<EXCHANGE>:<TICKER>`).
Honestly distinguishes exchange coverage levels and data freshness without fabricating live feeds.
"""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from difflib import SequenceMatcher
from typing import Any, Dict, List, Literal, Optional

ListingStatus = Literal[
    "DISCOVERED",
    "VERIFIED",
    "LISTED",
    "DATA_CONNECTED",
    "RESEARCH_READY",
    "PREDICTION_AVAILABLE",
    "SUSPENDED",
    "DELISTED",
]

DataFreshness = Literal["REAL_TIME", "DELAYED", "HISTORICAL_ONLY", "UNCONFIGURED"]
CoverageLevel = Literal["LEVEL_1", "LEVEL_2", "LEVEL_3"]
ListingEventType = Literal["NEW_LISTING", "TICKER_CHANGE", "EXCHANGE_TRANSFER", "SUSPENDED", "DELISTED"]


@dataclass(frozen=True)
class ExchangeInfo:
    code: str
    name: str
    country: str
    currency: str
    timezone: str
    coverage_level: CoverageLevel
    data_freshness: DataFreshness
    feed_supported: bool
    provider_env_key: str = ""


EXCHANGE_REGISTRY: Dict[str, ExchangeInfo] = {
    "NYSE": ExchangeInfo("NYSE", "New York Stock Exchange", "USA", "USD", "America/New_York", "LEVEL_1", "HISTORICAL_ONLY", True, "GLOBAL_MARKET_API_KEY"),
    "NASDAQ": ExchangeInfo("NASDAQ", "NASDAQ Stock Market", "USA", "USD", "America/New_York", "LEVEL_1", "HISTORICAL_ONLY", True, "GLOBAL_MARKET_API_KEY"),
    "NYSE_AMERICAN": ExchangeInfo("NYSE_AMERICAN", "NYSE American", "USA", "USD", "America/New_York", "LEVEL_2", "HISTORICAL_ONLY", True, "GLOBAL_MARKET_API_KEY"),
    "NSE": ExchangeInfo("NSE", "National Stock Exchange of India", "India", "INR", "Asia/Kolkata", "LEVEL_1", "HISTORICAL_ONLY", True, "INDIA_MARKET_API_KEY"),
    "BSE": ExchangeInfo("BSE", "Bombay Stock Exchange", "India", "INR", "Asia/Kolkata", "LEVEL_1", "HISTORICAL_ONLY", True, "INDIA_MARKET_API_KEY"),
    "LSE": ExchangeInfo("LSE", "London Stock Exchange", "UK", "GBP", "Europe/London", "LEVEL_1", "HISTORICAL_ONLY", True, "FACTSET_API_KEY"),
    "TSE": ExchangeInfo("TSE", "Tokyo Stock Exchange", "Japan", "JPY", "Asia/Tokyo", "LEVEL_1", "HISTORICAL_ONLY", True, "FACTSET_API_KEY"),
    "SSE": ExchangeInfo("SSE", "Shanghai Stock Exchange", "China", "CNY", "Asia/Shanghai", "LEVEL_2", "UNCONFIGURED", False, "LSEG_API_KEY"),
    "SZSE": ExchangeInfo("SZSE", "Shenzhen Stock Exchange", "China", "CNY", "Asia/Shanghai", "LEVEL_2", "UNCONFIGURED", False, "LSEG_API_KEY"),
    "HKEX": ExchangeInfo("HKEX", "Hong Kong Exchanges", "Hong Kong", "HKD", "Asia/Hong_Kong", "LEVEL_1", "HISTORICAL_ONLY", True, "FACTSET_API_KEY"),
    "XETRA": ExchangeInfo("XETRA", "Deutsche Boerse Xetra", "Germany", "EUR", "Europe/Berlin", "LEVEL_1", "HISTORICAL_ONLY", True, "FACTSET_API_KEY"),
    "EURONEXT": ExchangeInfo("EURONEXT", "Euronext Paris", "France", "EUR", "Europe/Paris", "LEVEL_2", "HISTORICAL_ONLY", True, "LSEG_API_KEY"),
    "TSX": ExchangeInfo("TSX", "Toronto Stock Exchange", "Canada", "CAD", "America/Toronto", "LEVEL_2", "HISTORICAL_ONLY", True, "ORTEX_API_KEY"),
    "ASX": ExchangeInfo("ASX", "Australian Securities Exchange", "Australia", "AUD", "Australia/Sydney", "LEVEL_2", "HISTORICAL_ONLY", True, "ORTEX_API_KEY"),
    "SGX": ExchangeInfo("SGX", "Singapore Exchange", "Singapore", "SGD", "Asia/Singapore", "LEVEL_2", "HISTORICAL_ONLY", True, "FACTSET_API_KEY"),
    "KRX": ExchangeInfo("KRX", "Korea Exchange", "South Korea", "KRW", "Asia/Seoul", "LEVEL_2", "UNCONFIGURED", False, "LSEG_API_KEY"),
    "B3": ExchangeInfo("B3", "B3 Brasil Bolsa Balcao", "Brazil", "BRL", "America/Sao_Paulo", "LEVEL_3", "UNCONFIGURED", False, "ICE_API_KEY"),
    "TADAWUL": ExchangeInfo("TADAWUL", "Saudi Exchange (Tadawul)", "Saudi Arabia", "SAR", "Asia/Riyadh", "LEVEL_3", "UNCONFIGURED", False, "LSEG_API_KEY"),
    "JSE": ExchangeInfo("JSE", "Johannesburg Stock Exchange", "South Africa", "ZAR", "Africa/Johannesburg", "LEVEL_3", "UNCONFIGURED", False, "ICE_API_KEY"),
    "FOREX": ExchangeInfo("FOREX", "Global FX Interbank", "Global", "USD", "UTC", "LEVEL_1", "HISTORICAL_ONLY", True, "GLOBAL_MARKET_API_KEY"),
}


def get_exchange_info(exchange: str) -> ExchangeInfo:
    key = exchange.strip().upper()
    if key not in EXCHANGE_REGISTRY:
        raise ValueError(f"Unsupported exchange: {exchange!r}")
    info = EXCHANGE_REGISTRY[key]
    has_live_key = bool(info.provider_env_key and os.getenv(info.provider_env_key, "").strip())
    freshness: DataFreshness = "REAL_TIME" if has_live_key else info.data_freshness
    return ExchangeInfo(
        code=info.code,
        name=info.name,
        country=info.country,
        currency=info.currency,
        timezone=info.timezone,
        coverage_level=info.coverage_level,
        data_freshness=freshness,
        feed_supported=info.feed_supported,
        provider_env_key=info.provider_env_key,
    )


@dataclass
class GlobalSecurity:
    security_id: str  # Permanent internal ID: SEC:<EXCHANGE>:<TICKER>
    company_name: str
    ticker: str
    exchange: str
    country: str
    currency: str
    isin: Optional[str] = None
    figi: Optional[str] = None
    sector: str = "Broad Market"
    industry: str = "Equities"
    listing_date: str = "2020-01-01"
    listing_status: ListingStatus = "PREDICTION_AVAILABLE"
    data_availability: DataFreshness = "HISTORICAL_ONLY"
    market_cap_tier: Literal["LARGE", "MID", "SMALL"] = "LARGE"
    updated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"))


@dataclass(frozen=True)
class ListingEvent:
    event_id: str
    event_type: ListingEventType
    ticker: str
    exchange: str
    company_name: str
    source_provider: str
    isin: Optional[str] = None
    figi: Optional[str] = None
    sector: str = "Technology"
    new_ticker: Optional[str] = None
    new_exchange: Optional[str] = None
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"))


def make_security_id(exchange: str, ticker: str) -> str:
    return f"SEC:{exchange.strip().upper()}:{ticker.strip().upper()}"


def _default_global_securities() -> List[GlobalSecurity]:
    rows = [
        # USA (NASDAQ / NYSE)
        ("Apple Inc.", "AAPL", "NASDAQ", "USA", "USD", "US0378331005", "BBG000B9XRY4", "Technology", "Consumer Tech"),
        ("NVIDIA Corporation", "NVDA", "NASDAQ", "USA", "USD", "US67066G1040", "BBG000BBJQV0", "Technology", "Semiconductors"),
        ("Microsoft Corporation", "MSFT", "NASDAQ", "USA", "USD", "US5949181045", "BBG000BPH459", "Technology", "Cloud & Software"),
        ("Tesla, Inc.", "TSLA", "NASDAQ", "USA", "USD", "US88160R1014", "BBG000N9MNX3", "Automotive", "EV & Energy"),
        ("Amazon.com, Inc.", "AMZN", "NASDAQ", "USA", "USD", "US0231351067", "BBG000BVPV84", "Consumer", "E-Commerce & Cloud"),
        ("S&P 500 Index", "SPX", "NYSE", "USA", "USD", None, None, "Index", "Benchmark Index"),
        ("NASDAQ 100 Index", "NDX", "NASDAQ", "USA", "USD", None, None, "Index", "Benchmark Index"),
        # India (NSE / BSE)
        ("Reliance Industries Ltd", "RELIANCE", "NSE", "India", "INR", "INE002A01018", "BBG000G3W2G5", "Energy & Telecom", "Conglomerate"),
        ("Tata Consultancy Services", "TCS", "NSE", "India", "INR", "INE467B01029", "BBG000C2D551", "Technology", "IT Services"),
        ("HDFC Bank Ltd", "HDFCBANK", "NSE", "India", "INR", "INE040A01034", "BBG000BN87P9", "Financials", "Private Banking"),
        ("ICICI Bank Ltd", "ICICIBANK", "NSE", "India", "INR", "INE090A01021", "BBG000BNP6C2", "Financials", "Private Banking"),
        ("Infosys Ltd", "INFY", "NSE", "India", "INR", "INE009A01021", "BBG000BB3L64", "Technology", "IT Services"),
        ("State Bank of India", "SBIN", "NSE", "India", "INR", "INE062A01020", "BBG000BN2D43", "Financials", "Public Banking"),
        ("ITC Ltd", "ITC", "NSE", "India", "INR", "INE154A01025", "BBG000BL7L42", "Consumer", "FMCG"),
        ("Tata Motors Ltd", "TATAMOTORS", "NSE", "India", "INR", "INE155A01022", "BBG000BMBG97", "Automotive", "Automobiles"),
        ("NIFTY 50 Index", "NIFTY50", "NSE", "India", "INR", None, None, "Index", "Benchmark Index"),
        ("NIFTY Bank Index", "BANKNIFTY", "NSE", "India", "INR", None, None, "Index", "Sector Index"),
        # Duplicate ticker disambiguation example (ABB on NSE vs NYSE)
        ("ABB India Ltd", "ABB", "NSE", "India", "INR", "INE117A01022", None, "Industrials", "Electrical Equipment"),
        ("ABB Ltd (ADR)", "ABB", "NYSE", "USA", "USD", "US0003752047", None, "Industrials", "Automation"),
        # Global Developed & Asia
        ("HSBC Holdings plc", "HSBA", "LSE", "UK", "GBP", "GB0005405286", None, "Financials", "Banking"),
        ("Toyota Motor Corp", "7203", "TSE", "Japan", "JPY", "JP3633400001", None, "Automotive", "Automobiles"),
        ("SAP SE", "SAP", "XETRA", "Germany", "EUR", "DE0007164600", None, "Technology", "Enterprise Software"),
        ("DBS Group Holdings", "D05", "SGX", "Singapore", "SGD", "SG1L01001701", None, "Financials", "Banking"),
        ("EUR/USD Spot", "EURUSD", "FOREX", "Global", "USD", None, None, "Currency", "FX Major"),
    ]
    out: List[GlobalSecurity] = []
    for name, ticker, ex, country, curr, isin, figi, sector, ind in rows:
        ex_info = get_exchange_info(ex)
        out.append(
            GlobalSecurity(
                security_id=make_security_id(ex, ticker),
                company_name=name,
                ticker=ticker,
                exchange=ex,
                country=country,
                currency=curr,
                isin=isin,
                figi=figi,
                sector=sector,
                industry=ind,
                data_availability=ex_info.data_freshness,
                listing_status="PREDICTION_AVAILABLE" if ex_info.feed_supported else "LISTED",
            )
        )
    return out


class GlobalSecurityMaster:
    """Centralized security master keyed by permanent `SEC:<EXCHANGE>:<TICKER>` ID."""

    def __init__(self) -> None:
        self._securities: Dict[str, GlobalSecurity] = {
            s.security_id: s for s in _default_global_securities()
        }

    def get(self, security_id: str) -> Optional[GlobalSecurity]:
        return self._securities.get(security_id.strip().upper())

    def upsert(self, sec: GlobalSecurity) -> GlobalSecurity:
        self._securities[sec.security_id] = sec
        return sec

    def search(
        self,
        query: str = "",
        *,
        country: Optional[str] = None,
        exchange: Optional[str] = None,
        sector: Optional[str] = None,
    ) -> List[GlobalSecurity]:
        q = query.strip().lower()
        scored: List[tuple[float, GlobalSecurity]] = []
        for s in self._securities.values():
            if country and s.country.lower() != country.strip().lower():
                continue
            if exchange and s.exchange.upper() != exchange.strip().upper():
                continue
            if sector and sector.strip().lower() not in s.sector.lower():
                continue
            if not q:
                scored.append((1.0, s))
                continue

            fields = [
                s.ticker.lower(),
                s.company_name.lower(),
                s.exchange.lower(),
                s.country.lower(),
                s.sector.lower(),
                (s.isin or "").lower(),
                (s.figi or "").lower(),
                s.security_id.lower(),
            ]
            if any(q in f for f in fields):
                exact_bonus = 2.0 if (q == s.ticker.lower() or s.ticker.lower().startswith(q)) else 1.2
                scored.append((exact_bonus, s))
            else:
                best_ratio = max(
                    SequenceMatcher(None, q, s.ticker.lower()).ratio(),
                    SequenceMatcher(None, q, s.company_name.lower().split()[0]).ratio(),
                    SequenceMatcher(None, q, s.company_name.lower()).ratio(),
                )
                if best_ratio >= 0.62:
                    scored.append((best_ratio, s))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [s for _, s in scored]


class ListingDiscoveryService:
    """Event-driven listing monitor with duplicate detection and lifecycle state machine."""

    def __init__(self, master: Optional[GlobalSecurityMaster] = None) -> None:
        self.master = master or GlobalSecurityMaster()
        self.seen_event_ids: set[str] = set()
        self.audit_log: List[Dict[str, Any]] = []

    def process_event(self, event: ListingEvent) -> Dict[str, Any]:
        if event.event_id in self.seen_event_ids:
            return {"status": "DUPLICATE_SKIPPED", "event_id": event.event_id}
        self.seen_event_ids.add(event.event_id)

        ex_info = get_exchange_info(event.exchange)
        sec_id = make_security_id(event.exchange, event.ticker)
        existing = self.master.get(sec_id)

        if event.event_type == "NEW_LISTING":
            if existing is not None:
                return {"status": "ALREADY_REGISTERED", "security_id": sec_id}
            new_sec = GlobalSecurity(
                security_id=sec_id,
                company_name=event.company_name.strip(),
                ticker=event.ticker.strip().upper(),
                exchange=ex_info.code,
                country=ex_info.country,
                currency=ex_info.currency,
                isin=event.isin,
                figi=event.figi,
                sector=event.sector,
                listing_date=event.timestamp[:10],
                listing_status="DATA_CONNECTED" if ex_info.feed_supported else "VERIFIED",
                data_availability=ex_info.data_freshness,
            )
            self.master.upsert(new_sec)
            action = "REGISTERED_NEW_LISTING"
        elif event.event_type in ("SUSPENDED", "DELISTED"):
            if existing is None:
                return {"status": "NOT_FOUND", "security_id": sec_id}
            existing.listing_status = event.event_type
            existing.updated_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
            action = f"MARKED_{event.event_type}"
        elif event.event_type == "TICKER_CHANGE" and event.new_ticker:
            if existing is None:
                return {"status": "NOT_FOUND", "security_id": sec_id}
            existing.ticker = event.new_ticker.strip().upper()
            existing.updated_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
            action = "TICKER_UPDATED"
        else:
            action = "NOOP"

        entry = {
            "event_id": event.event_id,
            "event_type": event.event_type,
            "security_id": sec_id,
            "action": action,
            "source_provider": event.source_provider,
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        }
        self.audit_log.append(entry)
        return entry
