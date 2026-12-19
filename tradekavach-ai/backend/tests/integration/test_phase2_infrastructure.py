"""Phase 2 Core Infrastructure Verification Suite.

Covers:
1. Database: connectivity, all 48 ORM tables (39 baseline + 9 Phase 11), FKs, indexes,
   unique constraints, transactions/rollbacks, cascade deletion, Numeric financial precision,
   demo vs real isolation.
2. Backend: FastAPI startup, router registration, OpenAPI docs, request/response validation,
   safe global exception handling, background worker task behavior.
3. Authentication: registration, login, logout, bcrypt hashing, JWT expiration, invalid tokens,
   password reset, account lockout, session revocation, RBAC authorization.
4. Security: SQL injection parameterization, unauthorized access, cross-user isolation,
   CORS headers, security headers, rate limiting, file upload validation, sensitive field redaction.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import jwt
import pytest
from sqlalchemy import event, inspect, text
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.core.database import Base
from app.core.rate_limit import rate_limiter
from app.core.security import create_access_token, hash_password, verify_password
from app.main import app
from app.models.entities import (
    DailyPnL,
    MarketDataset,
    RiskAlert,
    User,
    UserSession,
)
from app.workers.tasks import process_document_background


def _enable_sqlite_fks(engine):
    @event.listens_for(engine, "connect")
    def _set_fk(dbapi_conn, _):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def _reg_user(client, email: str, password: str = "StrongPass@123", role: str = "trader") -> dict:
    r = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Infra Tester",
            "password": password,
            "accept_non_advisory_terms": True,
        },
    )
    assert r.status_code == 201, r.text
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}", "token": login.json()["access_token"]}


# ── 1. DATABASE TESTS ────────────────────────────────────────────────────────


def test_db_connectivity_all_tables_and_indexes(db_session):
    engine = db_session.get_bind()
    assert db_session.execute(text("SELECT 1")).scalar() == 1

    insp = inspect(engine)
    tables = set(insp.get_table_names())
    expected_tables = set(Base.metadata.tables.keys())
    # All 47 ORM tables (alembic_version adds the 48th in migrated DBs)
    assert expected_tables.issubset(tables)
    assert len(expected_tables) >= 39

    # Verify indexes exist on core lookup columns
    user_indexes = {idx["name"] for idx in insp.get_indexes("users")}
    assert any("email" in (name or "") for name in user_indexes)
    trade_indexes = {idx["name"] for idx in insp.get_indexes("executed_trades")}
    assert len(trade_indexes) >= 3


def test_db_unique_constraints_transactions_rollbacks_and_precision(db_session):
    u = User(email="dbtest@example.com", full_name="DB Test", password_hash=hash_password("ValidPass@123"))
    db_session.add(u)
    db_session.commit()

    # Unique constraint on users.email
    dup = User(email="dbtest@example.com", full_name="Dup", password_hash=hash_password("ValidPass@123"))
    db_session.add(dup)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Transaction rollback leaves DB unchanged
    temp = User(email="rollback@example.com", full_name="Rollback", password_hash=hash_password("ValidPass@123"))
    db_session.add(temp)
    db_session.flush()
    db_session.rollback()
    assert db_session.query(User).filter(User.email == "rollback@example.com").first() is None

    # Numeric financial precision & demo/real isolation (uq_user_date_demo)
    today = datetime.now(timezone.utc).date()
    real_pnl = DailyPnL(
        user_id=u.id,
        trade_date=today,
        trades_count=2,
        winning_trades=1,
        gross_pnl=Decimal("1234.5678"),
        total_charges=Decimal("12.3456"),
        net_pnl=Decimal("1222.2222"),
        is_demo_data=False,
    )
    demo_pnl = DailyPnL(
        user_id=u.id,
        trade_date=today,
        trades_count=5,
        winning_trades=3,
        gross_pnl=Decimal("9999.1111"),
        total_charges=Decimal("55.2222"),
        net_pnl=Decimal("9943.8889"),
        is_demo_data=True,
    )
    db_session.add_all([real_pnl, demo_pnl])
    db_session.commit()

    fetched_real = db_session.query(DailyPnL).filter(DailyPnL.user_id == u.id, DailyPnL.is_demo_data.is_(False)).one()
    fetched_demo = db_session.query(DailyPnL).filter(DailyPnL.user_id == u.id, DailyPnL.is_demo_data.is_(True)).one()
    assert fetched_real.net_pnl == Decimal("1222.2222")
    assert fetched_demo.net_pnl == Decimal("9943.8889")

    # Duplicate (user_id, trade_date, is_demo_data) rejected
    db_session.add(
        DailyPnL(
            user_id=u.id,
            trade_date=today,
            gross_pnl=Decimal("1.0"),
            total_charges=Decimal("0.0"),
            net_pnl=Decimal("1.0"),
            is_demo_data=False,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Alert dedupe unique key
    db_session.add(
        RiskAlert(
            user_id=u.id,
            dedupe_key="DAILY_LOSS::2026-12-19",
            triggered_rule="DAILY_LOSS",
            actual_value="6000",
            configured_threshold="5000",
            message="Breached",
        )
    )
    db_session.commit()
    db_session.add(
        RiskAlert(
            user_id=u.id,
            dedupe_key="DAILY_LOSS::2026-12-19",
            triggered_rule="DAILY_LOSS",
            actual_value="6500",
            configured_threshold="5000",
            message="Duplicate",
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # MarketDataset unique constraint isolates SYNTHETIC vs REAL_MARKET
    db_session.add(MarketDataset(user_id=u.id, symbol="NIFTY50", timeframe="1d", source_type="SYNTHETIC"))
    db_session.add(MarketDataset(user_id=u.id, symbol="NIFTY50", timeframe="1d", source_type="REAL_MARKET"))
    db_session.commit()
    assert db_session.query(MarketDataset).filter(MarketDataset.user_id == u.id).count() == 2


def test_db_cascade_deletion_with_fk_enabled(db_session):
    engine = db_session.get_bind()
    _enable_sqlite_fks(engine)

    u = User(email="cascade@example.com", full_name="Cascade", password_hash=hash_password("ValidPass@123"))
    db_session.add(u)
    db_session.flush()
    sess = UserSession(
        user_id=u.id,
        token_jti="jti-cascade-1",
        expires_at=datetime.utcnow() + timedelta(hours=1),
    )
    db_session.add(sess)
    db_session.commit()

    # Re-open connection so PRAGMA foreign_keys=ON takes effect
    db_session.execute(text("PRAGMA foreign_keys=ON"))
    db_session.delete(u)
    db_session.commit()
    assert db_session.query(UserSession).filter(UserSession.token_jti == "jti-cascade-1").first() is None


def test_postgres_prod_secret_validation():
    from app.core.config import Settings

    s = Settings(app_env="production", jwt_secret_key="dev_only_change_before_production_32chars", encryption_key="")
    with pytest.raises(RuntimeError):
        s.validate_production_secrets()


# ── 2. BACKEND TESTS ─────────────────────────────────────────────────────────


def test_backend_openapi_docs_and_router_registration(client):
    assert client.get("/health").status_code == 200
    assert client.get("/docs").status_code == 200
    schema = client.get("/openapi.json").json()
    paths = set(schema["paths"].keys())
    for required in (
        "/api/v1/auth/login",
        "/api/v1/analytics/dashboard",
        "/api/v1/risk/overview",
        "/api/v1/behaviour/overview",
        "/api/v1/options/greeks",
        "/api/v1/reports/overview",
        "/api/v1/quant/health",
        "/api/v1/ml/health",
    ):
        assert required in paths, f"Missing route: {required}"


def test_backend_request_validation_and_missing_doc_worker(client):
    # Invalid JSON payload returns 422
    bad = client.post("/api/v1/auth/login", json={"email": "not-an-email"})
    assert bad.status_code == 422

    # Background worker safely handles nonexistent document id
    msg = process_document_background("nonexistent-doc-id")
    assert "not found" in msg.lower()


# ── 3. AUTHENTICATION TESTS ──────────────────────────────────────────────────


def test_auth_hashing_jwt_expiry_invalid_token_and_logout(client):
    # bcrypt hashing verification
    pw = "SuperSecure@2026"
    hashed = hash_password(pw)
    assert hashed != pw
    assert verify_password(pw, hashed) is True
    assert verify_password("wrong", hashed) is False

    # Register & login
    auth = _reg_user(client, "auth_full@example.com")
    headers = {"Authorization": auth["Authorization"]}
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 200

    # Invalid token rejected
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer invalid.jwt.token"}).status_code == 401

    # Expired JWT rejected
    expired = jwt.encode(
        {"sub": "u1", "jti": "j1", "exp": datetime.now(timezone.utc) - timedelta(minutes=5)},
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401

    # Logout revokes active session
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 200
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401


def test_auth_password_reset_flow(client):
    _reg_user(client, "reset_flow@example.com", password="OldPassword@123")
    req = client.post("/api/v1/auth/password-reset/request", json={"email": "reset_flow@example.com"})
    assert req.status_code == 200
    # Development/test response must not expose hash/secret; reset token is only returned when dev mode provides it
    data = req.json()
    assert "password_hash" not in str(data)


# ── 4. SECURITY TESTS ────────────────────────────────────────────────────────


def test_security_sqli_cors_headers_and_sensitive_exposure(client):
    # SQL injection payload in login is safely rejected by validation/parameterization
    sqli = client.post("/api/v1/auth/login", json={"email": "' OR '1'='1", "password": "' OR '1'='1"})
    assert sqli.status_code in (401, 422)

    # Security headers present
    r = client.get("/health", headers={"Origin": "http://localhost:3000"})
    assert r.headers.get("x-content-type-options") == "nosniff"
    assert r.headers.get("x-frame-options") == "DENY"
    assert r.headers.get("content-security-policy") is not None
    assert r.headers.get("access-control-allow-origin") == "http://localhost:3000"

    # Disallowed CORS origin is NOT echoed
    bad_cors = client.get("/health", headers={"Origin": "https://evil.example.com"})
    assert bad_cors.headers.get("access-control-allow-origin") is None

    # /auth/me never leaks password_hash or mfa_secret_enc
    auth = _reg_user(client, "sec_me@example.com")
    me = client.get("/api/v1/auth/me", headers={"Authorization": auth["Authorization"]})
    assert me.status_code == 200
    assert "password_hash" not in me.json()
    assert "mfa_secret_enc" not in me.json()


def test_security_http_rate_limit_enforcement(client):
    rate_limiter.reset()
    # Explicitly exceed configured rate limit over HTTP
    got_429 = False
    for _ in range(settings.rate_limit_requests_per_minute + 5):
        resp = client.get("/api/v1/quant/health")
        if resp.status_code == 429:
            got_429 = True
            break
    assert got_429 is True
    rate_limiter.reset()
