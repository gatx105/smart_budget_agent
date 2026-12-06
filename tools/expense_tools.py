"""Tools for recording and querying expenses."""

from typing import Any

from database.repository import (
    get_budget_periods_for_expense,
    get_budgets_for_expense,
    get_expense_summary as load_expense_summary,
    insert_expense,
    insert_expenses,
    query_expenses as load_expenses,
    sum_all_expenses,
    sum_expenses,
)
from tools.budget_logic import budget_status, validate_text
from tools.budget_tools import check_budget
from tools.categories import normalize_category
from tools.validation import validate_iso_date, validate_period

MAX_EXPENSES_PER_BATCH = 20


def _normalize_expense(
    item: str,
    amount: int,
    category: str,
    expense_date: str,
    note: str | None,
) -> dict[str, Any]:
    item = validate_text(item, "Expense item")
    category = normalize_category(category)
    expense_date = validate_iso_date(expense_date, "Expense date")
    if isinstance(amount, bool) or not isinstance(amount, int):
        raise ValueError("Expense amount must be an integer.")
    if amount <= 0:
        raise ValueError("Expense amount must be greater than zero.")
    if note is not None and not isinstance(note, str):
        raise ValueError("Expense note must be text.")
    return {
        "item": item,
        "amount": amount,
        "category": category,
        "expense_date": expense_date,
        "note": note,
    }


def get_budget_alerts_for_expense(category: str, expense_date: str) -> list[dict[str, Any]]:
    """Return warning and over-budget statuses that include a new expense."""
    budgets = get_budgets_for_expense(category, expense_date)
    alerts: list[dict[str, Any]] = []
    for budget in budgets:
        period_start = str(budget["period_start"])
        period_end = str(budget["period_end"])
        if budget["category"] == "總預算":
            spent = sum_all_expenses(period_start, period_end)
        else:
            spent = sum_expenses(category, period_start, period_end)
        status = budget_status(budget, spent)
        if status["status"] != "ok":
            alerts.append(status)

    for period in get_budget_periods_for_expense(expense_date):
        overview = check_budget(
            period_start=period["period_start"],
            period_end=period["period_end"],
        )
        if overview["category"] == "全部分類" and overview["status"] != "ok":
            alerts.append(overview)

    unique_alerts: dict[tuple[Any, ...], dict[str, Any]] = {}
    for alert in alerts:
        key = (
            alert["period_start"],
            alert["period_end"],
            alert["budget"],
            alert["spent"],
            alert["status"],
        )
        unique_alerts[key] = alert
    return list(unique_alerts.values())


def record_expense(
    item: str,
    amount: int,
    category: str,
    expense_date: str,
    note: str | None = None,
) -> dict[str, Any]:
    """Record a validated expense and include any resulting budget alerts."""
    normalized = _normalize_expense(item, amount, category, expense_date, note)

    expense_id = insert_expense(
        normalized["item"],
        normalized["amount"],
        normalized["category"],
        normalized["expense_date"],
        normalized["note"],
    )
    return {
        "id": expense_id,
        "item": normalized["item"],
        "amount": normalized["amount"],
        "category": normalized["category"],
        "expense_date": normalized["expense_date"],
        "budget_alerts": get_budget_alerts_for_expense(
            normalized["category"],
            normalized["expense_date"],
        ),
    }


def record_expenses(expenses: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Validate a batch before writing each expense and collecting alerts."""
    if (
        not isinstance(expenses, list)
        or not 1 <= len(expenses) <= MAX_EXPENSES_PER_BATCH
    ):
        raise ValueError(
            f"Expense batch must contain between 1 and {MAX_EXPENSES_PER_BATCH} items."
        )

    normalized_expenses: list[dict[str, Any]] = []
    required_fields = {"item", "amount", "category", "expense_date"}
    allowed_fields = required_fields | {"note"}
    for index, expense in enumerate(expenses, start=1):
        if not isinstance(expense, dict):
            raise ValueError(f"Expense {index} must be an object.")
        if set(expense).difference(allowed_fields):
            raise ValueError(f"Expense {index} contains unsupported fields.")
        if required_fields.difference(expense):
            raise ValueError(f"Expense {index} is missing required fields.")
        normalized_expenses.append(
            _normalize_expense(
                item=expense["item"],
                amount=expense["amount"],
                category=expense["category"],
                expense_date=expense["expense_date"],
                note=expense.get("note"),
            )
        )

    identifiers = insert_expenses(normalized_expenses)
    if len(identifiers) != len(normalized_expenses):
        raise RuntimeError("Database did not return an identifier for every expense.")
    return [
        {
            "id": identifier,
            **expense,
            "budget_alerts": get_budget_alerts_for_expense(
                expense["category"],
                expense["expense_date"],
            ),
        }
        for identifier, expense in zip(identifiers, normalized_expenses)
    ]


def query_expenses(
    period_start: str,
    period_end: str,
    category: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Query expense details in an inclusive date range."""
    period_start, period_end = validate_period(period_start, period_end)
    if category is not None:
        category = normalize_category(category)
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
        raise ValueError("Result limit must be an integer between 1 and 500.")
    return load_expenses(period_start, period_end, category, limit)


def get_expense_summary(
    period_start: str,
    period_end: str,
    category: str | None = None,
) -> dict[str, Any]:
    """Summarize expenses by category over an inclusive date range."""
    period_start, period_end = validate_period(period_start, period_end)
    if category is not None:
        category = normalize_category(category)
    return load_expense_summary(period_start, period_end, category)
