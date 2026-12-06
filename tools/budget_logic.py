"""Shared budget calculations and text validation."""

from typing import Any

ALERT_THRESHOLD = 85


def validate_text(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} cannot be empty.")
    return value.strip()


def budget_status(budget: dict[str, Any], spent: int) -> dict[str, Any]:
    amount = int(budget["amount"])
    percentage = (
        round(spent / amount * 100, 1)
        if amount > 0
        else (100.0 if spent > 0 else 0.0)
    )
    remaining = amount - spent
    status = (
        "over"
        if remaining < 0
        else "warning"
        if percentage >= ALERT_THRESHOLD
        else "ok"
    )
    return {
        "category": budget["category"],
        "budget": amount,
        "spent": spent,
        "remaining": remaining,
        "percentage": percentage,
        "status": status,
        "period_start": budget["period_start"],
        "period_end": budget["period_end"],
    }
