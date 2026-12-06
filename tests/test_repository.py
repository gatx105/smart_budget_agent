"""Database repository tests isolated in temporary SQLite files."""

import unittest
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

from database.repository import (
    get_budget,
    get_budgets_for_period,
    get_budget_periods_for_expense,
    get_expense_summary,
    insert_expense,
    insert_expenses,
    query_expenses,
    sum_expenses,
    sum_all_expenses,
    upsert_budget,
)


class RepositoryTests(unittest.TestCase):
    def test_summary_merges_simplified_and_traditional_category_labels(self) -> None:
        with TemporaryDirectory() as directory:
            db_path = Path(directory) / "test.db"
            insert_expense("炒飯", 300, "餐飲", "2026-12-06", db_path=db_path)
            insert_expense("午餐", 120, "餐饮", "2026-12-06", db_path=db_path)
            insert_expense("蛋餅", 100, "餐飲", "2026-12-06", db_path=db_path)

            summary = get_expense_summary(
                "2026-12-01",
                "2026-12-31",
                db_path=db_path,
            )
            matching_expenses = query_expenses(
                "2026-12-01",
                "2026-12-31",
                category="餐飲",
                db_path=db_path,
            )

        self.assertEqual(summary["total_amount"], 520)
        self.assertEqual(
            summary["categories"],
            [{"category": "餐飲", "total_amount": 520, "count": 3}],
        )
        self.assertEqual(len(matching_expenses), 3)
        self.assertEqual(
            {expense["category"] for expense in matching_expenses},
            {"餐飲"},
        )

    def test_all_category_total_includes_every_matching_expense(self) -> None:
        with TemporaryDirectory() as directory:
            db_path = Path(directory) / "test.db"
            insert_expense("午餐", 120, "餐飲", "2026-12-06", db_path=db_path)
            insert_expense("耳機", 6500, "電子產品", "2026-12-06", db_path=db_path)
            insert_expense("跨月消費", 99, "其他", "2027-01-01", db_path=db_path)
            upsert_budget("其他", 7000, "2026-12-01", "2026-12-31", db_path)
            budgets = get_budgets_for_period(
                "2026-12-01",
                "2026-12-31",
                db_path,
            )
            total = sum_all_expenses("2026-12-01", "2026-12-31", db_path)
            periods = get_budget_periods_for_expense("2026-12-06", db_path)

        self.assertEqual([budget["category"] for budget in budgets], ["其他"])
        self.assertEqual(total, 6620)
        self.assertEqual(
            periods,
            [{"period_start": "2026-12-01", "period_end": "2026-12-31"}],
        )

    def test_batch_insert_rolls_back_if_any_record_fails(self) -> None:
        with TemporaryDirectory() as directory:
            db_path = Path(directory) / "test.db"
            expenses = [
                {
                    "item": "午餐",
                    "amount": 100,
                    "category": "餐飲",
                    "expense_date": "2026-03-01",
                    "note": None,
                },
                {
                    "item": "錯誤金額",
                    "amount": 0,
                    "category": "測試",
                    "expense_date": "2026-03-01",
                    "note": None,
                },
            ]

            with self.assertRaises(sqlite3.IntegrityError):
                insert_expenses(expenses, db_path)
            rows = query_expenses(
                "2026-03-01",
                "2026-03-01",
                db_path=db_path,
            )

        self.assertEqual(rows, [])

    def test_budget_upsert_and_expense_queries(self) -> None:
        with TemporaryDirectory() as directory:
            db_path = Path(directory) / "test.db"
            insert_expense("午餐", 100, "餐飲", "2026-03-01", db_path=db_path)
            insert_expense("咖啡", 50, "餐飲", "2026-03-03", db_path=db_path)
            insert_expense("捷運", 30, "交通", "2026-03-02", db_path=db_path)
            insert_expense("晚餐", 60, "餐飲", "2026-03-10", db_path=db_path)

            first_id = upsert_budget("餐飲", 500, "2026-03-01", "2026-03-07", db_path)
            second_id = upsert_budget("餐飲", 450, "2026-03-01", "2026-03-07", db_path)

            budget = get_budget(
                "餐飲",
                "2026-03-01",
                "2026-03-07",
                db_path,
            )
            matching_expenses = query_expenses(
                "2026-03-01",
                "2026-03-07",
                db_path=db_path,
            )
            dining_expenses = query_expenses(
                "2026-03-01",
                "2026-03-07",
                category="餐飲",
                db_path=db_path,
            )
            summary = get_expense_summary(
                "2026-03-01",
                "2026-03-07",
                db_path=db_path,
            )
            total_spent = sum_expenses(
                "餐飲",
                "2026-03-01",
                "2026-03-07",
                db_path,
            )

        self.assertEqual(first_id, second_id)
        self.assertEqual(budget["amount"], 450)
        self.assertEqual(
            [row["item"] for row in matching_expenses],
            ["午餐", "捷運", "咖啡"],
        )
        self.assertEqual(
            [row["item"] for row in dining_expenses],
            ["午餐", "咖啡"],
        )
        self.assertEqual(total_spent, 150)
        self.assertEqual(summary["total_amount"], 180)
        self.assertEqual(summary["count"], 3)
