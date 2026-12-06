"""Tools for setting and checking budgets."""

from typing import Any

from database.repository import (
    get_budget,
    get_budgets_for_period,
    sum_all_expenses,
    sum_expenses,
    upsert_budget,
)
from tools.budget_logic import ALERT_THRESHOLD, budget_status
from tools.categories import TOTAL_BUDGET_CATEGORY, normalize_category
from tools.validation import validate_period


def set_budget(
    category: str,
    amount: int,
    period_start: str,
    period_end: str,
) -> dict[str, Any]:
    """Create or update a budget for one category and inclusive date range."""
    category = normalize_category(
        category,
        allow_total_budget=True,
        field_name="預算分類",
    )
    period_start, period_end = validate_period(period_start, period_end)
    if isinstance(amount, bool) or not isinstance(amount, int) or amount < 0:
        raise ValueError("Budget amount must be a non-negative integer.")

    budget_id = upsert_budget(category, amount, period_start, period_end)
    status = check_budget(
        period_start=period_start,
        period_end=period_end,
        category=category,
    )
    return {"id": budget_id, **status}


def check_budget(
    period_start: str,
    period_end: str,
    category: str | None = None,
) -> dict[str, Any]:
    """Calculate category usage or an all-category budget overview."""
    period_start, period_end = validate_period(period_start, period_end)
    if category is None:
        budgets = get_budgets_for_period(period_start, period_end)
        if not budgets:
            raise ValueError("No budget is configured for this category and period.")

        total_budget = next(
            (
                budget
                for budget in budgets
                if budget["category"] == TOTAL_BUDGET_CATEGORY
            ),
            None,
        )
        if total_budget is not None:
            budget = total_budget
        else:
            budget = {
                "category": "全部分類",
                "amount": sum(int(item["amount"]) for item in budgets),
                "period_start": period_start,
                "period_end": period_end,
            }
        spent = sum_all_expenses(period_start, period_end)
        return {
            **budget_status(budget, spent),
            "alert_threshold": ALERT_THRESHOLD,
        }

    category = normalize_category(
        category,
        allow_total_budget=True,
        field_name="預算分類",
    )
    budget = get_budget(category, period_start, period_end)
    if budget is None:
        raise ValueError("No budget is configured for this category and period.")
    if category == TOTAL_BUDGET_CATEGORY:
        spent = sum_all_expenses(period_start, period_end)
    else:
        spent = sum_expenses(category, period_start, period_end)
    return {
        **budget_status(budget, spent),
        "alert_threshold": ALERT_THRESHOLD,
    }
