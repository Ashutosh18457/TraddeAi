"""Tests for Global Exchange Registry, Security Master, Listing Discovery & Global Scanner."""

from __future__ import annotations

from amie.global_master import (
    EXCHANGE_REGISTRY,
    GlobalSecurityMaster,
    ListingDiscoveryService,
    ListingEvent,
    get_exchange_info,
    make_security_id,
)
from amie.global_scanner import GlobalOpportunityScanner, generate_security_research_report


def test_exchange_registry_and_duplicate_ticker_disambiguation():
    for ex in ("NYSE", "NASDAQ", "NSE", "BSE", "LSE", "TSE", "HKEX", "XETRA", "TSX", "ASX", "SGX", "B3", "TADAWUL", "JSE"):
        assert ex in EXCHANGE_REGISTRY
        info = get_exchange_info(ex)
        assert info.data_freshness in ("REAL_TIME", "DELAYED", "HISTORICAL_ONLY", "UNCONFIGURED")

    master = GlobalSecurityMaster()
    abb_matches = master.search("ABB")
    ids = {s.security_id for s in abb_matches}
    assert make_security_id("NSE", "ABB") in ids
    assert make_security_id("NYSE", "ABB") in ids
    assert len(ids) >= 2


def test_listing_discovery_lifecycle_and_dedupe():
    master = GlobalSecurityMaster()
    svc = ListingDiscoveryService(master)

    ev = ListingEvent(
        event_id="ev-nasdaq-001",
        event_type="NEW_LISTING",
        ticker="NEWAI",
        exchange="NASDAQ",
        company_name="NewAI Systems Inc.",
        source_provider="nasdaq_feed",
        isin="US0000000012",
    )
    res1 = svc.process_event(ev)
    assert res1["action"] == "REGISTERED_NEW_LISTING"
    sec = master.get("SEC:NASDAQ:NEWAI")
    assert sec is not None
    assert sec.listing_status == "DATA_CONNECTED"

    # Duplicate event skipped
    res_dup = svc.process_event(ev)
    assert res_dup["status"] == "DUPLICATE_SKIPPED"

    # Suspension stops predictions cleanly
    susp = ListingEvent(
        event_id="ev-nasdaq-002",
        event_type="SUSPENDED",
        ticker="NEWAI",
        exchange="NASDAQ",
        company_name="NewAI Systems Inc.",
        source_provider="nasdaq_feed",
    )
    svc.process_event(susp)
    rep = generate_security_research_report(master.get("SEC:NASDAQ:NEWAI"))  # type: ignore[arg-type]
    assert rep["recommendation"] == "NO_TRADE"


def test_multi_horizon_3way_probabilities_and_scanner():
    master = GlobalSecurityMaster()
    nvda = master.get("SEC:NASDAQ:NVDA")
    assert nvda is not None

    for h in ("15m", "1h", "1d", "1w", "1m", "3m", "6m", "1y"):
        rep = generate_security_research_report(nvda, horizon=h)  # type: ignore[arg-type]
        total_p = rep["bullish_probability"] + rep["bearish_probability"] + rep["neutral_probability"]
        assert abs(total_p - 1.0) < 0.01
        assert rep["market_view"] in ("Bullish", "Bearish", "Neutral")
        assert rep["mode"] == "RESEARCH_ONLY"

    scanner = GlobalOpportunityScanner(master)
    opps = scanner.scan(filter_type="ALL", horizon="1d", limit=10)
    assert len(opps) == 10
    scores = [o["risk_adjusted_score"] for o in opps]
    assert scores == sorted(scores, reverse=True)


def test_fuzzy_search_and_autonomous_research_scheduler():
    from amie.global_scanner import AutonomousResearchScheduler

    master = GlobalSecurityMaster()
    fuzzy = master.search("Nvdia")
    assert any(s.ticker == "NVDA" for s in fuzzy)

    sched = AutonomousResearchScheduler(master)
    sched.enqueue("SEC:NASDAQ:NVDA", "NEW_MARKET_DATA", horizon="1d")
    done = sched.process_next()
    assert done is not None
    assert done["status"] == "COMPLETED"
    assert "SEC:NASDAQ:NVDA:1d" in sched.cache

    # Unknown security fails gracefully after retries
    sched.enqueue("SEC:NYSE:DOESNOTEXIST", "NEW_STOCK_DISCOVERED")
    failed = sched.process_next()
    assert failed is not None
    assert failed["status"] == "FAILED"
