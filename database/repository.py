"""Database access functions used by application tools."""

import sqlite3
from pathlib import Path
from typing import Any

from database.db_setup import get_connection, initialize_database
from tools.categories import (
    canonicalize_stored_category,
    category_query_values,
)


def _get_initialized_connection(db_path: Path | str | None) -> sqlite3.Connection:
    if db_path is None:
        initialize_database()
        return get_connection()
    initialize_database(db_path)
    return get_connection(db_path)


def insert_expense(
    item: str,
    amount: int,
    category: str,
    expense_date: str,
    note: str | None = None,
    db_path: Path | str | None = None,
) -> int:
    """Insert one expense and return its generated identifier."""
    connection = _get_initialized_connection(db_path)
    try:
        cursor = connection.execute(
            """
            INSERT INTO expenses (item, amount, category, expense_date, note)
            VALUES (?, ?, ?, ?, ?)
            """,
            (item, amount, category, expense_date, note),
        )
        connection.commit()
        return int(cursor.lastrowid)
    finally:
        connection.close()


def insert_expenses(
    expenses: list[dict[str, Any]],
    db_path: Path | str | None = None,
) -> list[int]:
    """Insert a batch atomically and return its generated identifiers."""
    connection = _get_initialized_connection(db_path)
    try:
        identifiers: list[int] = []
        with connection:
            for expense in expenses:
                cursor = connection.execute(
                    """
                    INSERT INTO expenses (item, amount, category, expense_date, note)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        expense["item"],
                        expense["amount"],
                        expense["category"],
                        expense["expense_date"],
                        expense["note"],
                    ),
                )
                identifiers.append(int(cursor.lastrowid))
        return identifiers
    finally:
        connection.close()


def upsert_budget(
    category: str,
    amount: int,
    period_start: str,
    period_end: str,
    db_path: Path | str | None = None,
) -> int:
    """Create or update a budget for an exact category and period."""
    connection = _get_initialized_connection(db_path)
    try:
        connection.execute(
            """
            INSERT INTO budgets (category, amount, period_start, period_end)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(category, period_start, period_end)
            DO UPDATE SET amount = excluded.amount
            """,
            (category, amount, period_start, period_end),
        )
        row = connection.execute(
            """
            SELECT id FROM budgets
            WHERE category = ? AND period_start = ? AND period_end = ?
            """,
            (category, period_start, period_end),
        ).fetchone()
        connection.commit()
        return int(row["id"])
    finally:
        connection.close()


def get_budget(
    category: str,
    period_start: str,
    period_end: str,
    db_path: Path | str | None = None,
) -> dict[str, Any] | None:
    """Return one exact category-period budget, if configured."""
    connection = _get_initialized_connection(db_path)
    try:
        row = connection.execute(
            """
            SELECT id, category, amount, period_start, period_end
            FROM budgets
            WHERE category = ? AND period_start = ? AND period_end = ?
            """,
            (category, period_start, period_end),
        ).fetchone()
        return dict(row) if row is not None else None
    finally:
        connection.close()


def get_budgets_for_period(
    period_start: str,
    period_end: str,
    db_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    """Return all budgets configured for an exact inclusive period."""
    connection = _get_initialized_connection(db_path)
    try:
        rows = connection.execute(
            """
            SELECT id, category, amount, period_start, period_end
            FROM budgets
            WHERE period_start = ? AND period_end = ?
            ORDER BY category
            """,
            (period_start, period_end),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        connection.close()


def get_budgets_for_expense(
    category: str,
    expense_date: str,
    db_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    """Return budgets for this category whose period contains the expense date."""
    category_values = category_query_values(category)
    connection = _get_initialized_connection(db_path)
    try:
        rows = connection.execute(
            """
            SELECT id, category, amount, period_start, period_end
            FROM budgets
            WHERE (category IN ({category_placeholders}) OR category = '總預算')
                AND period_start <= ? AND period_end >= ?
            ORDER BY period_start, period_end
            """.format(
                category_placeholders=", ".join("?" for _ in category_values)
            ),
            (*category_values, expense_date, expense_date),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        connection.close()


def get_budget_periods_for_expense(
    expense_date: str,
    db_path: Path | str | None = None,
) -> list[dict[str, str]]:
    """Return unique configured budget periods containing the expense date."""
    connection = _get_initialized_connection(db_path)
    try:
        rows = connection.execute(
            """
            SELECT DISTINCT period_start, period_end
            FROM budgets
            WHERE period_start <= ? AND period_end >= ?
            ORDER BY period_start, period_end
            """,
            (expense_date, expense_date),
        ).fetchall()
        return [
            {
                "period_start": str(row["period_start"]),
                "period_end": str(row["period_end"]),
            }
            for row in rows
        ]
    finally:
        connection.close()


def sum_expenses(
    category: str,
    period_start: str,
    period_end: str,
    db_path: Path | str | None = None,
) -> int:
    """Sum expenses for a category within an inclusive date range."""
    category_values = category_query_values(category)
    connection = _get_initialized_connection(db_path)
    try:
        row = connection.execute(
            """
            SELECT COALESCE(SUM(amount), 0) AS spent
            FROM expenses
            WHERE category IN ({category_placeholders})
                AND expense_date >= ? AND expense_date <= ?
            """.format(
                category_placeholders=", ".join("?" for _ in category_values)
            ),
            (*category_values, period_start, period_end),
        ).fetchone()
        return int(row["spent"])
    finally:
        connection.close()


def sum_all_expenses(
    period_start: str,
    period_end: str,
    db_path: Path | str | None = None,
) -> int:
    """Sum expenses across all categories within an inclusive date range."""
    connection = _get_initialized_connection(db_path)
    try:
        row = connection.execute(
            """
            SELECT COALESCE(SUM(amount), 0) AS spent
            FROM expenses
            WHERE expense_date >= ? AND expense_date <= ?
            """,
            (period_start, period_end),
        ).fetchone()
        return int(row["spent"])
    finally:
        connection.close()


def query_expenses(
    period_start: str,
    period_end: str,
    category: str | None = None,
    limit: int = 100,
    db_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    """Return matching expenses in date and insertion order."""
    connection = _get_initialized_connection(db_path)
    try:
        conditions = ["expense_date >= ?", "expense_date <= ?"]
        parameters: list[Any] = [period_start, period_end]
        if category is not None:
            category_values = category_query_values(category)
            conditions.append(
                f"category IN ({', '.join('?' for _ in category_values)})"
            )
            parameters.extend(category_values)
        parameters.append(limit)
        rows = connection.execute(
            f"""
            SELECT id, item, amount, category, expense_date, note, created_at
            FROM expenses
            WHERE {" AND ".join(conditions)}
            ORDER BY expense_date, id
            LIMIT ?
            """,
            parameters,
        ).fetchall()
        results = [dict(row) for row in rows]
        for result in results:
            result["category"] = canonicalize_stored_category(
                str(result["category"])
            )
        return results
    finally:
        connection.close()


def get_expense_summary(
    period_start: str,
    period_end: str,
    category: str | None = None,
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    """Return expense totals grouped by category for an inclusive date range."""
    connection = _get_initialized_connection(db_path)
    try:
        conditions = ["expense_date >= ?", "expense_date <= ?"]
        parameters: list[Any] = [period_start, period_end]
        if category is not None:
            category_values = category_query_values(category)
            conditions.append(
                f"category IN ({', '.join('?' for _ in category_values)})"
            )
            parameters.extend(category_values)
        where_clause = " AND ".join(conditions)
        rows = connection.execute(
            f"""
            SELECT category, SUM(amount) AS total_amount, COUNT(*) AS count
            FROM expenses
            WHERE {where_clause}
            GROUP BY category
            ORDER BY total_amount DESC, category
            """,
            parameters,
        ).fetchall()
        category_totals: dict[str, dict[str, Any]] = {}
        for row in rows:
            category = canonicalize_stored_category(str(row["category"]))
            aggregate = category_totals.setdefault(
                category,
                {"category": category, "total_amount": 0, "count": 0},
            )
            aggregate["total_amount"] += int(row["total_amount"])
            aggregate["count"] += int(row["count"])
        categories = sorted(
            category_totals.values(),
            key=lambda row: (-row["total_amount"], row["category"]),
        )
        return {
            "period_start": period_start,
            "period_end": period_end,
            "total_amount": sum(int(row["total_amount"]) for row in categories),
            "count": sum(int(row["count"]) for row in categories),
            "categories": categories,
        }
    finally:
        connection.close()
