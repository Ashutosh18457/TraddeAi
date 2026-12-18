from datetime import date

from app.models.entities import GeneratedReport
from app.workers.tasks import execute_scheduled_report_job


def _reg(client, email: str) -> tuple[dict[str, str], str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Reports Tester",
            "password": "StrongPassword123!",
            "preferred_language": "en",
            "accept_non_advisory_terms": True,
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    return {"Authorization": f"Bearer {data['access_token']}"}, data["user"]["id"]


def test_reports_endpoints_require_auth(client):
    for path in (
        "/api/v1/reports/overview",
        "/api/v1/reports",
        "/api/v1/reports/performance-score",
        "/api/v1/reports/performance-history",
        "/api/v1/reports/charges-analysis",
        "/api/v1/reports/behaviour-summary",
        "/api/v1/reports/risk-summary",
    ):
        assert client.get(path).status_code == 401


def test_tradereport_full_flow_exports_isolation_and_scheduler(client, db_session):
    headers_a, user_a_id = _reg(client, "rep_a@example.com")
    headers_b, _ = _reg(client, "rep_b@example.com")

    # Upload 6 trades on 2026-12-18 for User A
    csv_payload = (
        b"symbol,segment,trade_type,quantity,price,order_execution_time,broker\n"
        b"NIFTY26DEC24500CE,FNO_OPT,BUY,75,100.00,2026-12-18 09:20:00,groww\n"
        b"NIFTY26DEC24500CE,FNO_OPT,SELL,75,112.00,2026-12-18 09:35:00,groww\n"
        b"NIFTY26DEC24500PE,FNO_OPT,BUY,75,100.00,2026-12-18 09:50:00,groww\n"
        b"NIFTY26DEC24500PE,FNO_OPT,SELL,75,108.00,2026-12-18 10:10:00,groww\n"
        b"BANKNIFTY26DEC52000CE,FNO_OPT,BUY,30,200.00,2026-12-18 11:00:00,angelone\n"
        b"BANKNIFTY26DEC52000CE,FNO_OPT,SELL,30,185.00,2026-12-18 11:20:00,angelone\n"
        b"BANKNIFTY26DEC52100PE,FNO_OPT,BUY,30,180.00,2026-12-18 11:45:00,angelone\n"
        b"BANKNIFTY26DEC52100PE,FNO_OPT,SELL,30,195.00,2026-12-18 12:10:00,angelone\n"
        b"NIFTY26DEC24600CE,FNO_OPT,BUY,75,80.00,2026-12-18 13:45:00,groww\n"
        b"NIFTY26DEC24600CE,FNO_OPT,SELL,75,90.00,2026-12-18 14:10:00,groww\n"
        b"NIFTY26DEC24600PE,FNO_OPT,BUY,75,85.00,2026-12-18 14:20:00,groww\n"
        b"NIFTY26DEC24600PE,FNO_OPT,SELL,75,79.00,2026-12-18 14:40:00,groww\n"
    )
    up = client.post(
        "/api/v1/uploads/tradebook",
        headers=headers_a,
        files={"file": ("rep.csv", csv_payload, "text/csv")},
        data={"broker_name": "groww"},
    )
    assert up.status_code == 201

    # Generate DAILY & CUSTOM reports
    gen = client.post(
        "/api/v1/reports/generate",
        headers=headers_a,
        json={"report_type": "DAILY", "period_start": "2026-12-18", "period_end": "2026-12-18", "is_demo_data": False},
    )
    assert gen.status_code == 201
    report_id = gen.json()["id"]
    assert gen.json()["performance"]["total_trades"] == 6
    assert gen.json()["scorecard"]["overall_score"] is not None

    custom_bad = client.post(
        "/api/v1/reports/custom",
        headers=headers_a,
        json={"period_start": "2026-12-20", "period_end": "2026-12-10"},
    )
    assert custom_bad.status_code == 400

    # Exports: PDF, CSV, XLSX
    assert client.get(f"/api/v1/reports/{report_id}/download?format=pdf", headers=headers_a).content.startswith(b"%PDF")
    assert b"Gross PnL" in client.get(f"/api/v1/reports/{report_id}/download?format=csv", headers=headers_a).content
    assert client.get(f"/api/v1/reports/{report_id}/download?format=xlsx", headers=headers_a).content.startswith(b"PK")

    # Insights & History
    ins = client.get(f"/api/v1/reports/{report_id}/insights", headers=headers_a)
    assert ins.status_code == 200 and len(ins.json()) >= 1
    assert len(client.get("/api/v1/reports/performance-history", headers=headers_a).json()) >= 1

    # User B isolation checks
    assert client.get(f"/api/v1/reports/{report_id}", headers=headers_b).status_code == 404
    assert client.get(f"/api/v1/reports/{report_id}/download?format=pdf", headers=headers_b).status_code == 404
    assert client.delete(f"/api/v1/reports/{report_id}", headers=headers_b).status_code == 404

    # Automated scheduling duplicate prevention & failure handling
    sched = client.put(
        "/api/v1/reports/schedules",
        headers=headers_a,
        json={"daily_enabled": True, "timezone": "Asia/Kolkata"},
    )
    assert sched.status_code == 200

    job1 = execute_scheduled_report_job(db_session, user_a_id, "DAILY", reference_date=date(2026, 12, 18))
    job2 = execute_scheduled_report_job(db_session, user_a_id, "DAILY", reference_date=date(2026, 12, 18))
    assert job1.status == "COMPLETED"
    assert job1.id == job2.id  # Prevented duplicate scheduled report

    # Failed job handling (inactive/missing user)
    try:
        execute_scheduled_report_job(db_session, "missing-user-id", "DAILY")
        assert False, "Expected ValueError"
    except ValueError:
        pass

    # Delete report
    assert client.delete(f"/api/v1/reports/{report_id}", headers=headers_a).status_code == 200
    assert db_session.query(GeneratedReport).filter(GeneratedReport.id == report_id).first() is None
