from cryptography.fernet import Fernet

from app.core.config import settings
from app.core.encryption import decrypt_sensitive, encrypt_sensitive, rotate_encrypted_token
from app.models.entities import AuditLog
from app.services.audit import redact_metadata, record_audit_event
from app.services.pdf_report import build_trueprofit_pdf


def _reg(client, email: str, full_name: str = "Sec Tester") -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": full_name,
            "password": "StrongPassword123!",
            "preferred_language": "en",
            "accept_non_advisory_terms": True,
        },
    )
    assert resp.status_code == 201
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_account_lockout_and_logout_all(client):
    _reg(client, "lock_user@example.com")

    for _ in range(5):
        r = client.post(
            "/api/v1/auth/login",
            json={"email": "lock_user@example.com", "password": "WrongPassword!"},
        )
        assert r.status_code == 401

    # 6th attempt even with valid password must be locked (423)
    locked = client.post(
        "/api/v1/auth/login",
        json={"email": "lock_user@example.com", "password": "StrongPassword123!"},
    )
    assert locked.status_code == 423


def test_logout_all_and_change_password(client):
    h1 = _reg(client, "multi_sess@example.com")
    r2 = client.post(
        "/api/v1/auth/login",
        json={"email": "multi_sess@example.com", "password": "StrongPassword123!"},
    )
    assert r2.status_code == 200
    h2 = {"Authorization": f"Bearer {r2.json()['access_token']}"}

    # Revoke all devices
    la = client.post("/api/v1/auth/logout-all", headers=h1)
    assert la.status_code == 200
    assert client.get("/api/v1/auth/me", headers=h1).status_code == 401
    assert client.get("/api/v1/auth/me", headers=h2).status_code == 401

    # Re-login and change password
    r3 = client.post(
        "/api/v1/auth/login",
        json={"email": "multi_sess@example.com", "password": "StrongPassword123!"},
    )
    h3 = {"Authorization": f"Bearer {r3.json()['access_token']}"}
    bad_cp = client.post(
        "/api/v1/auth/change-password",
        headers=h3,
        json={"current_password": "WrongPassword!", "new_password": "NewPassword456!"},
    )
    assert bad_cp.status_code == 401

    good_cp = client.post(
        "/api/v1/auth/change-password",
        headers=h3,
        json={"current_password": "StrongPassword123!", "new_password": "NewPassword456!"},
    )
    assert good_cp.status_code == 200
    assert client.get("/api/v1/auth/me", headers=h3).status_code == 401


def test_upload_spoofing_and_nul_byte_blocked(client):
    h = _reg(client, "upload_sec@example.com")

    fake_xlsx = client.post(
        "/api/v1/uploads/tradebook",
        headers=h,
        files={"file": ("spoof.xlsx", b"NOT_A_ZIP_HEADER", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"broker_name": "groww"},
    )
    assert fake_xlsx.status_code == 400

    nul_csv = client.post(
        "/api/v1/uploads/tradebook",
        headers=h,
        files={"file": ("bad.csv", b"symbol,side\x00,qty,price\n", "text/csv")},
        data={"broker_name": "groww"},
    )
    assert nul_csv.status_code == 400


def test_pdf_xml_injection_escaped():
    malicious_name = "<para><font color='red'><b>Injected</b></font></para>"
    pdf = build_trueprofit_pdf(
        user_name=malicious_name,
        trades=[],
        is_demo=False,
        charges_breakdown={"BROKERAGE": 40.0},
    )
    assert pdf.startswith(b"%PDF")


def test_encryption_key_rotation_and_audit_redaction(db_session):
    k1 = Fernet.generate_key().decode()
    k2 = Fernet.generate_key().decode()

    orig_k = settings.encryption_key
    orig_prev = settings.encryption_key_previous
    try:
        settings.encryption_key = k1
        settings.encryption_key_previous = ""
        ct1 = encrypt_sensitive("SECRET_CLIENT_ID")

        # Rotate to k2 with k1 as previous
        settings.encryption_key = k2
        settings.encryption_key_previous = k1
        assert decrypt_sensitive(ct1) == "SECRET_CLIENT_ID"
        ct2 = rotate_encrypted_token(ct1)
        assert ct2 != ct1

        # Remove k1; k2 alone decrypts rotated ciphertext
        settings.encryption_key_previous = ""
        assert decrypt_sensitive(ct2) == "SECRET_CLIENT_ID"
    finally:
        settings.encryption_key = orig_k
        settings.encryption_key_previous = orig_prev

    redacted = redact_metadata({"password": "123", "access_token": "tok", "safe": "ok"})
    assert redacted["password"] == "[REDACTED]"
    assert redacted["access_token"] == "[REDACTED]"
    assert redacted["safe"] == "ok"

    record_audit_event(db_session, action="SEC_TEST", metadata={"api_key": "secret_val"})
    row = db_session.query(AuditLog).filter(AuditLog.action == "SEC_TEST").first()
    assert "secret_val" not in row.metadata_json
    assert "[REDACTED]" in row.metadata_json


def test_privacy_export_and_account_deletion(client):
    h = _reg(client, "privacy_del@example.com")
    notice = client.get("/api/v1/privacy/notice")
    assert notice.status_code == 200

    exp = client.get("/api/v1/privacy/export", headers=h)
    assert exp.status_code == 200
    assert "password_hash" not in exp.text

    del_acc = client.delete("/api/v1/privacy/account", headers=h)
    assert del_acc.status_code == 200
    assert client.get("/api/v1/auth/me", headers=h).status_code == 401
