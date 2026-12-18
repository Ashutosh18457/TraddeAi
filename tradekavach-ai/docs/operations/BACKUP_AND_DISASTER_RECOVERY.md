# TradeKavach AI — Backup, Disaster Recovery & Privacy Runbook

## 1. Recovery Objectives
- **Recovery Point Objective (RPO):** 15 minutes (via PostgreSQL WAL archiving / frequent snapshot schedule) or 24 hours for basic daily `pg_dump` setups.
- **Recovery Time Objective (RTO):** 60 minutes for full service restoration from encrypted backup onto clean container infrastructure.

## 2. Database Backup Procedure (Encrypted)
Run automated daily/hourly dumps encrypted with AES-256 before moving off-host to restricted object storage (S3/GCS with KMS + IAM least privilege):

```bash
# Example encrypted PostgreSQL backup
pg_dump -Fc -U "$POSTGRES_USER" "$POSTGRES_DB" \
  | openssl enc -aes-256-cbc -salt -pbkdf2 -pass env:BACKUP_PASSPHRASE \
  -out "tradekavach_$(date -u +%Y%m%dT%H%M%SZ).dump.enc"
```

- **Retention Policy:** 7 daily backups, 4 weekly backups, 3 monthly backups (subject to user erasure workflows and applicable legal retention rules).
- **Access Control:** Backup storage bucket must enforce private ACLs, server-side encryption, MFA delete, and zero public access.

## 3. Redis & Uploaded Files Recovery
- **Redis:** Used strictly for ephemeral sliding-window rate limiting and RQ job queuing (`appendonly yes` in `docker-compose.prod.yml`). Rate-limit buckets rebuild organically; failed scheduled report jobs retry safely via `ReportGenerationJob`.
- **Uploaded Tradebooks (`UPLOAD_DIR`):** Stored with SHA-256 checksums and encrypted paths; should be backed up to encrypted object storage with lifecycle expiration matching user retention policies.

## 4. Isolated Restoration Verification Procedure
Before promoting backups to production, verify restoration in an isolated staging database (do **not** test directly on production):

```bash
openssl enc -d -aes-256-cbc -pbkdf2 -pass env:BACKUP_PASSPHRASE \
  -in tradekavach_backup.dump.enc -out restored.dump
pg_restore -U "$POSTGRES_USER" -d tradekavach_restore_test --clean --if-exists restored.dump
rm -f restored.dump
```

*(Note: Because Docker and PostgreSQL are not installed on this development workstation, automated restore verification has NOT yet been executed here and must be run in staging before production go-live.)*

## 5. Security Incident & Breach Response Summary
1. **Contain:** Revoke compromised JWT sessions (`POST /api/v1/auth/logout-all` or rotate `JWT_SECRET_KEY`), rotate `ENCRYPTION_KEY` via `ENCRYPTION_KEY_PREVIOUS` + `MultiFernet`, and disable affected accounts/API credentials.
2. **Investigate:** Preserve `audit_logs` (anonymized/tamper-checked) and determine scope without exposing raw secrets.
3. **Notify:** Follow applicable notification timelines (including CERT-In 6-hour incident reporting assessment in India and DPDP / GDPR breach notification obligations where applicable, guided by legal counsel).
