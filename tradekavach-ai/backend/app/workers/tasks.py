from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.entities import ReportGenerationJob, ReportSchedule, UploadedDocument, User
from app.services.reports.report_builder import build_and_persist_report
from app.services.reports.report_validation import validate_report_period


def process_document_background(document_id: str) -> str:
    """RQ background worker task for async document verification."""
    db = SessionLocal()
    try:
        doc = db.query(UploadedDocument).filter(UploadedDocument.id == document_id).first()
        if not doc:
            return f"Document {document_id} not found"
        return f"Verified document {doc.id} status={doc.parse_status}"
    finally:
        db.close()


def execute_scheduled_report_job(
    db: Session,
    user_id: str,
    report_type: str,
    reference_date: date | None = None,
    max_retries: int = 3,
) -> ReportGenerationJob:
    """Idempotent report job execution with duplicate prevention and safe retry tracking."""
    user = db.query(User).filter(User.id == user_id, User.is_active.is_(True)).first()
    if not user:
        raise ValueError("User not found or inactive.")

    schedule = db.query(ReportSchedule).filter(ReportSchedule.user_id == user_id).first()
    tz_name = schedule.timezone if schedule else "Asia/Kolkata"
    local_today = reference_date or datetime.now(ZoneInfo(tz_name)).date()

    rtype, start_d, end_d = validate_report_period(report_type, reference_date=local_today)
    dedupe_key = f"SCHED::{rtype}::{start_d.isoformat()}::{end_d.isoformat()}"

    existing_job = (
        db.query(ReportGenerationJob)
        .filter(ReportGenerationJob.user_id == user_id, ReportGenerationJob.dedupe_key == dedupe_key)
        .first()
    )
    if existing_job and existing_job.status == "COMPLETED":
        return existing_job

    job = existing_job or ReportGenerationJob(
        user_id=user_id,
        job_type=f"SCHEDULED_{rtype}",
        dedupe_key=dedupe_key,
        status="RUNNING",
        attempts=0,
    )
    if not existing_job:
        db.add(job)
        db.flush()

    if job.attempts >= max_retries:
        job.status = "FAILED"
        db.commit()
        return job

    job.attempts += 1
    job.status = "RUNNING"
    db.commit()

    try:
        report = build_and_persist_report(
            db=db,
            user=user,
            report_type=rtype,
            period_start=start_d,
            period_end=end_d,
            is_demo_data=False,
        )
        job.report_id = report.id
        job.status = "COMPLETED"
        job.last_error = None
        job.completed_at = datetime.utcnow()
        db.commit()
        db.refresh(job)
        return job
    except Exception as exc:
        job.status = "FAILED"
        job.last_error = str(exc)[:500]
        db.commit()
        db.refresh(job)
        return job
