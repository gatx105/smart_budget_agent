"""Shared validation helpers for user-provided dates."""

from datetime import date


def validate_iso_date(value: str, field_name: str) -> str:
    """Validate a real calendar date represented as YYYY-MM-DD."""
    if not isinstance(value, str):
        raise ValueError(f"{field_name} must use YYYY-MM-DD format.")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{field_name} must use YYYY-MM-DD format.") from exc
    if parsed.isoformat() != value:
        raise ValueError(f"{field_name} must use YYYY-MM-DD format.")
    return value


def validate_period(period_start: str, period_end: str) -> tuple[str, str]:
    """Validate an inclusive date range and return its normalized values."""
    start = validate_iso_date(period_start, "Period start")
    end = validate_iso_date(period_end, "Period end")
    if start > end:
        raise ValueError("Period start cannot be after period end.")
    return start, end
