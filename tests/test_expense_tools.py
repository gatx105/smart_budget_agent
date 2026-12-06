"""Focused validation tests for the expense Tool."""

import unittest
from unittest.mock import patch

from tools.expense_tools import (
    get_budget_alerts_for_expense,
    get_expense_summary,
    record_expense,
    record_expenses,
)


class ExpenseToolTests(unittest.TestCase):
    def test_valid_expense_calls_repository(self) -> None:
        with patch(
            "tools.expense_tools.insert_expense",
            return_value=12,
        ) as insert_expense, patch(
            "tools.expense_tools.get_budget_alerts_for_expense",
            return_value=[],
        ):
            result = record_expense(
                item="午餐",
                amount=120,
                category="餐飲",
                expense_date="2026-11-22",
            )

        insert_expense.assert_called_once_with(
            "午餐",
            120,
            "餐飲",
            "2026-11-22",
            None,
        )
        self.assertEqual(result["id"], 12)

    def test_category_alias_is_stored_as_canonical_category(self) -> None:
        with patch(
            "tools.expense_tools.insert_expense",
            return_value=13,
        ) as insert_expense, patch(
            "tools.expense_tools.get_budget_alerts_for_expense",
            return_value=[],
        ):
            result = record_expense(
                item="午餐",
                amount=120,
                category="餐饮",
                expense_date="2026-11-22",
            )

        insert_expense.assert_called_once_with(
            "午餐",
            120,
            "餐飲",
            "2026-11-22",
            None,
        )
        self.assertEqual(result["category"], "餐飲")

    def test_unknown_category_is_rejected_before_insert(self) -> None:
        with patch("tools.expense_tools.insert_expense") as insert_expense:
            with self.assertRaisesRegex(ValueError, "分類「待確認」不在支援清單"):
                record_expense(
                    item="耳機盒",
                    amount=300,
                    category="待確認",
                    expense_date="2026-11-22",
                )

        insert_expense.assert_not_called()

    def test_food_synonym_is_normalized_for_summary_query(self) -> None:
        expected = {
            "total_amount": 520,
            "count": 3,
            "categories": [{"category": "餐飲", "total_amount": 520, "count": 3}],
        }
        with patch(
            "tools.expense_tools.load_expense_summary",
            return_value=expected,
        ) as load_summary:
            result = get_expense_summary(
                "2026-12-01",
                "2026-12-31",
                category="飲食消費",
            )

        load_summary.assert_called_once_with(
            "2026-12-01",
            "2026-12-31",
            "餐飲",
        )
        self.assertEqual(result, expected)

    def test_invalid_calendar_date_is_rejected_before_insert(self) -> None:
        with patch("tools.expense_tools.insert_expense") as insert_expense:
            with self.assertRaisesRegex(ValueError, "YYYY-MM-DD"):
                record_expense(
                    item="午餐",
                    amount=120,
                    category="餐飲",
                    expense_date="2026-02-30",
                )

        insert_expense.assert_not_called()

    def test_record_includes_warning_after_budget_threshold(self) -> None:
        budget = {
            "category": "餐飲",
            "amount": 1000,
            "period_start": "2026-11-01",
            "period_end": "2026-11-30",
        }
        with patch("tools.expense_tools.insert_expense", return_value=13), patch(
            "tools.expense_tools.get_budgets_for_expense",
            return_value=[budget],
        ), patch(
            "tools.expense_tools.get_budget_periods_for_expense",
            return_value=[],
        ), patch("tools.expense_tools.sum_expenses", return_value=850):
            result = record_expense(
                item="午餐",
                amount=100,
                category="餐飲",
                expense_date="2026-11-22",
            )

        self.assertEqual(result["budget_alerts"][0]["status"], "warning")

    def test_overall_budget_alert_counts_other_categories(self) -> None:
        overview = {
            "category": "全部分類",
            "budget": 7000,
            "spent": 6200,
            "remaining": 800,
            "percentage": 88.6,
            "status": "warning",
            "period_start": "2026-11-01",
            "period_end": "2026-11-30",
        }
        with patch(
            "tools.expense_tools.get_budgets_for_expense",
            return_value=[],
        ), patch(
            "tools.expense_tools.get_budget_periods_for_expense",
            return_value=[
                {
                    "period_start": "2026-11-01",
                    "period_end": "2026-11-30",
                }
            ],
        ), patch("tools.expense_tools.check_budget", return_value=overview):
            alerts = get_budget_alerts_for_expense("餐飲", "2026-11-22")

        self.assertEqual(alerts, [overview])

    def test_batch_validates_all_items_before_writing(self) -> None:
        expenses = [
            {
                "item": "咖啡",
                "amount": 65,
                "category": "餐飲",
                "expense_date": "2026-03-01",
            },
            {
                "item": "便當",
                "amount": 110,
                "category": "餐飲",
                "expense_date": "2026-02-30",
            },
        ]
        with patch("tools.expense_tools.insert_expenses") as insert_expenses:
            with self.assertRaisesRegex(ValueError, "YYYY-MM-DD"):
                record_expenses(expenses)

        insert_expenses.assert_not_called()

    def test_batch_records_each_expense(self) -> None:
        expenses = [
            {
                "item": "咖啡",
                "amount": 65,
                "category": "餐飲",
                "expense_date": "2026-03-01",
            },
            {
                "item": "捷運",
                "amount": 25,
                "category": "交通",
                "expense_date": "2026-03-01",
            },
        ]
        with patch(
            "tools.expense_tools.insert_expenses",
            return_value=[1, 2],
        ) as insert_expenses, patch(
            "tools.expense_tools.get_budget_alerts_for_expense",
            return_value=[],
        ):
            results = record_expenses(expenses)

        self.assertEqual([result["id"] for result in results], [1, 2])
        insert_expenses.assert_called_once()

    def test_zero_amount_is_rejected(self) -> None:
        with patch("tools.expense_tools.insert_expense") as insert_expense:
            with self.assertRaisesRegex(ValueError, "greater than zero"):
                record_expense(
                    item="測試",
                    amount=0,
                    category="餐飲",
                    expense_date="2026-11-22",
                )

        insert_expense.assert_not_called()
