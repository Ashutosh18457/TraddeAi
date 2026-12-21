"""Global Stock Discovery, Search, Multi-Horizon Research & Opportunity Scanner API."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import User
from app.services.quant.engine_bridge import _ensure_quant_engine_on_path

_ensure_quant_engine_on_path()

from amie.global_master import (  # noqa: E402
    EXCHANGE_REGISTRY,
    GlobalSecurityMaster,
    ListingDiscoveryService,
    ListingEvent,
    get_exchange_info,
)
from amie.global_scanner import (  # noqa: E402
    AutonomousResearchScheduler,
    GlobalOpportunityScanner,
    PredictionHorizon,
    ScannerFilter,
    generate_security_research_report,
)

router = APIRouter(prefix="/global", tags=["Global Autonomous Stock Discovery"])

_MASTER = GlobalSecurityMaster()
_DISCOVERY = ListingDiscoveryService(_MASTER)
_SCANNER = GlobalOpportunityScanner(_MASTER)
_SCHEDULER = AutonomousResearchScheduler(_MASTER)


class ListingEventRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str
    event_type: Literal["NEW_LISTING", "TICKER_CHANGE", "EXCHANGE_TRANSFER", "SUSPENDED", "DELISTED"]
    ticker: str
    exchange: str
    company_name: str
    source_provider: str = "manual_feed"
    isin: Optional[str] = None
    figi: Optional[str] = None
    sector: str = "Technology"
    new_ticker: Optional[str] = None


@router.get("/exchanges")
def list_global_exchanges(current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    all_secs = _MASTER.search("")
    exchanges = []
    for code in EXCHANGE_REGISTRY:
        info = get_exchange_info(code)
        ex_secs = [s for s in all_secs if s.exchange == info.code]
        active_secs = [s for s in ex_secs if s.listing_status not in ("SUSPENDED", "DELISTED")]
        rt_cnt = sum(1 for s in ex_secs if s.data_availability == "REAL_TIME")
        del_cnt = sum(1 for s in ex_secs if s.data_availability == "DELAYED")
        hist_cnt = sum(1 for s in ex_secs if s.data_availability == "HISTORICAL_ONLY")
        exchanges.append(
            {
                "code": info.code,
                "name": info.name,
                "country": info.country,
                "currency": info.currency,
                "timezone": info.timezone,
                "coverage_level": info.coverage_level,
                "data_freshness": info.data_freshness,
                "feed_supported": info.feed_supported,
                "registered_securities": len(ex_secs),
                "active_securities": len(active_secs),
                "realtime_count": rt_cnt,
                "delayed_count": del_cnt,
                "historical_only_count": hist_cnt,
                "data_provider": info.provider_env_key or "local_curated",
                "integration_health": "CONNECTED" if info.feed_supported else "UNCONFIGURED",
                "last_sync": max((s.updated_at for s in ex_secs), default=None),
            }
        )
    return {"count": len(exchanges), "exchanges": exchanges}


@router.get("/search")
def search_global_stocks(
    q: str = Query(default="", max_length=80),
    country: Optional[str] = Query(default=None),
    exchange: Optional[str] = Query(default=None),
    sector: Optional[str] = Query(default=None),
    horizon: PredictionHorizon = Query(default="1d"),
    direction: Optional[Literal["Bullish", "Bearish", "Neutral"]] = Query(default=None),
    risk_level: Optional[Literal["Low", "Medium", "High"]] = Query(default=None),
    limit: int = Query(default=15, ge=1, le=50),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    matches = _MASTER.search(q, country=country, exchange=exchange, sector=sector)[:limit]
    items: List[Dict[str, Any]] = []
    for sec in matches:
        rep = generate_security_research_report(sec, horizon=horizon)
        if direction and rep.get("market_view") != direction:
            continue
        if risk_level and rep.get("risk_level") != risk_level:
            continue
        items.append(rep)
    return {"query": q, "horizon": horizon, "count": len(items), "results": items}


@router.get("/securities/{security_id}/report")
def get_security_report(
    security_id: str,
    horizon: PredictionHorizon = Query(default="1d"),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    sec = _MASTER.get(security_id)
    if sec is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Security '{security_id}' not found.")
    return generate_security_research_report(sec, horizon=horizon)


@router.get("/scanner")
def run_global_scanner(
    filter: ScannerFilter = Query(default="ALL"),
    horizon: PredictionHorizon = Query(default="1d"),
    country: Optional[str] = Query(default=None),
    exchange: Optional[str] = Query(default=None),
    limit: int = Query(default=15, ge=1, le=50),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    opps = _SCANNER.scan(filter_type=filter, horizon=horizon, country=country, exchange=exchange, limit=limit)
    return {
        "mode": "RESEARCH_ONLY",
        "filter": filter,
        "horizon": horizon,
        "count": len(opps),
        "opportunities": opps,
    }


@router.post("/discovery/event", status_code=status.HTTP_201_CREATED)
def ingest_listing_event(
    payload: ListingEventRequest,
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    try:
        ev = ListingEvent(
            event_id=payload.event_id,
            event_type=payload.event_type,
            ticker=payload.ticker,
            exchange=payload.exchange,
            company_name=payload.company_name,
            source_provider=payload.source_provider,
            isin=payload.isin,
            figi=payload.figi,
            sector=payload.sector,
            new_ticker=payload.new_ticker,
        )
        res = _DISCOVERY.process_event(ev)
        if res.get("action") == "REGISTERED_NEW_LISTING":
            _SCHEDULER.enqueue(res["security_id"], "NEW_STOCK_DISCOVERED", horizon="1d")
            _SCHEDULER.process_next()
        return res
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.get("/listings/new")
def list_new_global_listings(current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    return {
        "count": len(_DISCOVERY.audit_log),
        "events": list(reversed(_DISCOVERY.audit_log[-25:])),
    }


@router.get("/scheduler/status")
def get_research_scheduler_status(current_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    return {
        "queued_count": len(_SCHEDULER.queue),
        "completed_count": len(_SCHEDULER.completed),
        "cached_reports": len(_SCHEDULER.cache),
        "recent_jobs": list(reversed(_SCHEDULER.completed[-15:])),
    }
