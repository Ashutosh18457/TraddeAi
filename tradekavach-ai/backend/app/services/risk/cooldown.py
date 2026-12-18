from datetime import datetime, timedelta
from typing import Optional


def compute_cooldown_state(
    active_session_expires_at: Optional[datetime],
    manual_pause_active: bool,
    now: Optional[datetime] = None,
) -> dict:
    """Compute live cooldown countdown and whether session has expired."""
    current = now or datetime.utcnow()
    if active_session_expires_at is None:
        return {
            "is_active": manual_pause_active,
            "manual_pause_active": manual_pause_active,
            "remaining_seconds": 0,
            "expired": False,
        }

    remaining = int((active_session_expires_at - current).total_seconds())
    if remaining <= 0:
        return {
            "is_active": manual_pause_active,
            "manual_pause_active": manual_pause_active,
            "remaining_seconds": 0,
            "expired": True,
        }

    return {
        "is_active": True,
        "manual_pause_active": manual_pause_active,
        "remaining_seconds": remaining,
        "expired": False,
    }


def calculate_expiry(duration_minutes: int, start_time: Optional[datetime] = None) -> datetime:
    base = start_time or datetime.utcnow()
    return base + timedelta(minutes=duration_minutes)
