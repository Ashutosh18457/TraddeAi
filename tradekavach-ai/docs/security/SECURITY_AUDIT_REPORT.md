# TradeKavach AI — Phase 8 Security & Production-Readiness Audit Report

**Audit Scope:** Existing implemented modules in `tradekavach-ai/` — **Phase 1 (TrueProfit)**, **Phase 2 (TradingMirror AI)**, **Phase 3 (RiskKavach)**, **Phase 4 (OptionLens AI)**, and **Phase 5 (TradeReport AI)**, plus Docker & CI/CD configuration.  
**Scope Reality Check:** **Phase 6 (Global Broker Integrations)** and **Phase 7 (Enterprise & B2B Multi-Tenant Platform)** are **NOT yet implemented** in `tradekavach-ai/`. No compliance certification, SEBI exemption, or regulatory approval is claimed.  
**Execution Status Note:** Because `python`, `node`, `npm`, and `docker` are not installed on this Windows host, static code auditing and remediation were completed, while **runtime test execution (`pytest`, `bandit`, `pip-audit`, `trivy`, `npm audit`, `npm run build`) remains pending** in a Docker/Linux/Python+Node environment.

---

## Security Findings & Remediation Register

### Finding 1 — [HIGH] Missing Login Brute-Force Lockout & Multi-Device Session Revocation
- **Vulnerability:** `/api/v1/auth/login` relied only on a global 120 req/min IP limit without per-account progressive lockout or a mechanism to revoke all active user sessions across devices.
- **Affected Component:** `backend/app/api/routes/auth.py`, `backend/app/models/entities.py`.
- **Potential Impact:** Credential stuffing / brute-force password guessing and inability to terminate compromised sessions across devices.
- **Reproduction Steps:** Send repeated `POST /api/v1/auth/login` requests with invalid passwords; previously no lockout occurred.
- **Recommended Remediation:** Add per-IP+email rate limit (`15/5m`), `failed_login_attempts` counter + `locked_until` (`423 Locked` after 5 failures), `POST /api/v1/auth/logout-all`, and `POST /api/v1/auth/change-password`.
- **Fix Status:** **Remediated in Code** (`auth.py`, `entities.py`, migration `20261218_0006_phase8_security_hardening.py`).
- **Verification Evidence:** Negative tests authored in `backend/tests/test_security_hardening.py` (`test_account_lockout_and_logout_all`, `test_logout_all_and_change_password`). *Runtime execution pending.*

### Finding 2 — [HIGH] Unescaped User Input in ReportLab PDF Generation (XML Markup Injection / DoS)
- **Vulnerability:** `user_name`, report `headline`, and `narrative` values were interpolated directly into `reportlab.platypus.Paragraph(...)` XML strings without escaping.
- **Affected Component:** `backend/app/services/pdf_report.py`, `backend/app/services/reports/report_export.py`.
- **Potential Impact:** Malformed `<` / `&` characters or injected tags in a user's `full_name` could crash PDF generation (DoS) or alter PDF markup.
- **Reproduction Steps:** Register with `full_name = "<para><font color='red'><b>Injected</b></font></para>"` and export PDF.
- **Recommended Remediation:** Escape all dynamic text passed to `Paragraph(...)` with `xml.sax.saxutils.escape()`.
- **Fix Status:** **Remediated in Code** (`pdf_report.py`, `report_export.py`).
- **Verification Evidence:** Test authored in `test_security_hardening.py::test_pdf_xml_injection_escaped`. *Runtime execution pending.*

### Finding 3 — [HIGH] Missing File Content Signature Validation & Orphaned Uploaded Files on Deletion
- **Vulnerability:** `/api/v1/uploads/tradebook` validated only `.csv`/`.xlsx` filename suffixes without checking binary signatures (`PK\x03\x04` for XLSX, absence of NUL bytes for CSV, uncompressed size check) and left encrypted-path files on disk after document/account deletion.
- **Affected Component:** `backend/app/api/routes/uploads.py`, `backend/app/api/routes/privacy.py`.
- **Potential Impact:** Extension spoofing, spreadsheet zip-bomb resource exhaustion, and residual uploaded files remaining on disk after user erasure.
- **Reproduction Steps:** Upload binary payload named `spoof.xlsx` or delete a document and inspect `UPLOAD_DIR`.
- **Recommended Remediation:** Verify `PK\x03\x04` + uncompressed archive size `<= 50 MB` for `.xlsx`, block `\x00` in `.csv`, sanitize basename, and unlink verified in-bounds files (`Path.resolve().is_relative_to()`) upon deletion.
- **Fix Status:** **Remediated in Code** (`uploads.py`, `privacy.py`).
- **Verification Evidence:** Test authored in `test_security_hardening.py::test_upload_spoofing_and_nul_byte_blocked`. *Runtime execution pending.*

### Finding 4 — [MEDIUM] Missing Production Secret Fail-Fast & Key Rotation Support
- **Vulnerability:** `Settings` had a default `jwt_secret_key` without startup validation when `APP_ENV=production`, and `encryption.py` used a single Fernet key with no rotation path.
- **Affected Component:** `backend/app/core/config.py`, `backend/app/core/encryption.py`, `backend/app/main.py`.
- **Potential Impact:** Accidental deployment with default dev secrets and inability to rotate `ENCRYPTION_KEY` without breaking decryption of existing records.
- **Recommended Remediation:** Enforce `settings.validate_production_secrets()` at startup and use `MultiFernet` with `ENCRYPTION_KEY_PREVIOUS`.
- **Fix Status:** **Remediated in Code** (`config.py`, `encryption.py`, `main.py`).
- **Verification Evidence:** Key rotation test authored in `test_security_hardening.py::test_encryption_key_rotation_and_audit_redaction`. *Runtime execution pending.*

### Finding 5 — [MEDIUM] Containers Running as Root & Unauthenticated Dev Services
- **Vulnerability:** `backend/Dockerfile` and `frontend/Dockerfile` ran processes as `root`; no hardened production Compose or CI/CD DevSecOps workflow existed.
- **Affected Component:** `backend/Dockerfile`, `frontend/Dockerfile`, `docker-compose.prod.yml` (new), `.github/workflows/devsecops.yml` (new).
- **Potential Impact:** Elevated container breakout blast radius and unauthenticated internal Redis/Postgres exposure if deployed with dev Compose.
- **Recommended Remediation:** Add non-root users (`appuser`, `nextjs`), create `docker-compose.prod.yml` (internal bridge network, localhost-only app ports, Redis `--requirepass`, `no-new-privileges:true`), and add Bandit/pip-audit/Trivy/npm-audit CI workflow.
- **Fix Status:** **Remediated in Code**. *Container build & Trivy scan pending CI/Docker execution.*

### Finding 6 — [MEDIUM] Missing Sensitive Metadata Redaction, Global 500 Handler & Data Export/Account Deletion
- **Vulnerability:** `record_audit_event` stored raw `metadata` dicts without redacting sensitive keys; `main.py` lacked an explicit global unhandled-exception sanitizer and CSP/Permissions-Policy headers; `privacy.py` lacked user data export and full account deletion routes.
- **Affected Component:** `backend/app/services/audit.py`, `backend/app/main.py`, `backend/app/api/routes/privacy.py`.
- **Potential Impact:** Accidental secret logging, verbose 500 responses, and incomplete DPDP/GDPR data subject rights workflows.
- **Recommended Remediation:** Recursive `redact_metadata`, global 500 handler, CSP/HSTS headers, `GET /privacy/notice`, `GET /privacy/export`, and `DELETE /privacy/account`.
- **Fix Status:** **Remediated in Code**.
- **Verification Evidence:** Authored in `test_security_hardening.py::test_privacy_export_and_account_deletion`. *Runtime execution pending.*

### Finding 7 — [INFORMATIONAL] Unimplemented Phases & Pending Runtime Checks
- **Observation:** Phases 6 (Global Broker Integrations) and 7 (Enterprise Multi-Tenant B2B) are not yet built; live broker OAuth/webhooks and multi-tenant org isolation cannot be audited until implemented.
- **Recommended Remediation:** Complete Phases 6 & 7, then run full automated SAST (`bandit`), SCA (`pip-audit`, `npm audit`), container scan (`trivy`), `pytest -v`, and isolated backup restore verification.
