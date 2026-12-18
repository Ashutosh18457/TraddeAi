from datetime import date, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


class ReportValidationError(ValueError):
    """Raised when report parameters or date ranges are invalid."""


def validate_report_period(
    report_type: str,
    period_start: date | None = None,
    period_end: date | None = None,
    reference_date: date | None = None,
) -> tuple[str, date, date]:
    """Validate and resolve canonical (report_type, period_start, period_end)."""
    rtype = report_type.strip().upper()
    if rtype not in ("DAILY", "WEEKLY", "MONTHLY", "CUSTOM"):
        raise ReportValidationError("report_type must be DAILY, WEEKLY, MONTHLY, or CUSTOM.")

    ref = reference_date or date.today()

    if rtype == "DAILY":
        target = period_end or period_start or ref
        return rtype, target, target

    if rtype == "WEEKLY":
        end_d = period_end or ref
        start_d = period_start or (end_d - timedelta(days=6))
        if start_d > end_d:
            raise ReportValidationError("period_start cannot be after period_end.")
        return rtype, start_d, end_d

    if rtype == "MONTHLY":
        end_d = period_end or ref
        start_d = period_start or end_d.replace(day=1)
        if start_d > end_d:
            raise ReportValidationError("period_start cannot be after period_end.")
        return rtype, start_d, end_d

    # CUSTOM
    if period_start is None or period_end is None:
        raise ReportValidationError("CUSTOM reports require both period_start and period_end.")
    if period_start > period_end:
        raise ReportValidationError("period_start cannot be after period_end.")
    if (period_end - period_start).days > 366:
        raise ReportValidationError("Custom report date range cannot exceed 366 days.")
    return rtype, period_start, period_end


def validate_timezone(tz_name: str) -> str:
    try:
        ZoneInfo(tz_name)
        return tz_name
    except ZoneInfoNotFoundError as exc:
        raise ReportValidationError(f"Unsupported timezone: {tz_name}") from exc
