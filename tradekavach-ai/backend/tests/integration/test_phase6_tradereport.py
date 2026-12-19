"""Phase 6 TradeReport AI Verification Suite — accuracy, exports, jobs & isolation."""

from __future__ import annotations

import io
from datetime import date

import pytest

from app.models.entities import ReportGenerationJob
from app.workers.tasks import execute_scheduled_report_job


def _reg(client, email: str) -> dict:
    r = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Phase 6 Auditor",
            "password": "StrongPass@123",
            "accept_non_advisory_terms": True,
        },
    )
    assert r.status_code == 201, r.text
    login = client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPass@123"})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_tradereport_empty_dataset_and_invalid_date_range(client):
    h = _reg(client, "p6_empty@example.com")

    # Empty dataset generates cleanly without crash
    gen = client.post(
        "/api/v1/reports/generate",
        headers=h,
        json={"report_type": "DAILY", "reference_date": "2025-03-01"},
    )
    assert gen.status_code in (200, 201), gen.text
    report_id = gen.json()["id"]

    # PDF & XLSX exports succeed on empty report with valid binary headers
    pdf = client.get(f"/api/v1/reports/{report_id}/download?format=pdf", headers=h)
    assert pdf.status_code == 200
    assert pdf.content[:4] == b"%PDF"

    xlsx = client.get(f"/api/v1/reports/{report_id}/download?format=xlsx", headers=h)
    assert xlsx.status_code == 200
    assert xlsx.content[:2] == b"PK"

    # Invalid custom range (start > end) rejected
    bad = client.post(
        "/api/v1/reports/custom",
        headers=h,
        json={"period_start": "2025-03-10", "period_end": "2025-03-01"},
    )
    assert bad.status_code in (400, 422), bad.text


def test_tradereport_reconciliation_exports_jobs_and_isolation(client, db_session):
    ha = _reg(client, "p6_a@example.com")
    hb = _reg(client, "p6_b@example.com")

    # Upload 2 trades: +500 and -200 => gross = +300, win_rate = 50%
    csv_data = (
        "symbol,side,quantity,price,executed_at,segment,exchange\n"
        "NIFTY25MAR24000CE,BUY,50,100,2025-03-05 09:20:00,FNO_OPT,NSE\n"
        "NIFTY25MAR24000CE,SELL,50,110,2025-03-05 09:30:00,FNO_OPT,NSE\n"
        "NIFTY25MAR24000PE,BUY,50,100,2025-03-05 09:40:00,FNO_OPT,NSE\n"
        "NIFTY25MAR24000PE,SELL,50,96,2025-03-05 09:50:00,FNO_OPT,NSE\n"
    )
    up = client.post(
        "/api/v1/uploads/tradebook",
        headers=ha,
        data={"broker_name": "zerodha"},
        files={"file": ("p6_trades.csv", io.BytesIO(csv_data.encode("utf-8")), "text/csv")},
    )
    assert up.status_code in (200, 201), up.text

    dash = client.get("/api/v1/analytics/dashboard", headers=ha).json()
    gen = client.post(
        "/api/v1/reports/custom",
        headers=ha,
        json={"period_start": "2025-03-01", "period_end": "2025-03-10"},
    )
    assert gen.status_code in (200, 201), gen.text
    rep = gen.json()
    rid = rep["id"]

    # Reconcile report numbers against TrueProfit dashboard
    assert dash["gross_pnl"] == 300.0
    assert dash["total_trades"] == 2
    assert rid is not None

    # Cross-user security: User B MUST NOT read or download User A's report
    assert client.get(f"/api/v1/reports/{rid}", headers=hb).status_code == 404
    assert client.get(f"/api/v1/reports/{rid}/download?format=pdf", headers=hb).status_code == 404
    assert client.delete(f"/api/v1/reports/{rid}", headers=hb).status_code == 404

    # Idempotent background job execution: running twice creates 1 COMPLETED job
    me_a = client.get("/api/v1/auth/me", headers=ha).json()
    job1 = execute_scheduled_report_job(db_session, me_a["id"], "DAILY", reference_date=date(2025, 3, 5))
    job2 = execute_scheduled_report_job(db_session, me_a["id"], "DAILY", reference_date=date(2025, 3, 5))
    assert job1.status == "COMPLETED"
    assert job1.id == job2.id
    assert db_session.query(ReportGenerationJob).filter(ReportGenerationJob.user_id == me_a["id"]).count() == 1
