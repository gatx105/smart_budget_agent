"""Tests for budget validation, status, and threshold calculations."""

import unittest
from unittest.mock import patch

from tools.budget_tools import check_budget, set_budget


class BudgetToolTests(unittest.TestCase):
    def test_set_budget_returns_current_status(self) -> None:
        budget = {
            "category": "餐飲",
            "amount": 1000,
            "period_start": "2026-03-01",
            "period_end": "2026-03-31",
        }
        with patch("tools.budget_tools.upsert_budget", return_value=7), patch(
            "tools.budget_tools.get_budget",
            return_value=budget,
        ), patch("tools.budget_tools.sum_expenses", return_value=900):
            result = set_budget("餐飲", 1000, "2026-03-01", "2026-03-31")

        self.assertEqual(result["id"], 7)
        self.assertEqual(result["remaining"], 100)
        self.assertEqual(result["status"], "warning")

    def test_set_budget_normalizes_category_alias(self) -> None:
        budget = {
            "category": "餐飲",
            "amount": 1000,
            "period_start": "2026-03-01",
            "period_end": "2026-03-31",
        }
        with patch(
            "tools.budget_tools.upsert_budget",
            return_value=7,
        ) as upsert, patch(
            "tools.budget_tools.get_budget",
            return_value=budget,
        ), patch("tools.budget_tools.sum_expenses", return_value=0):
            set_budget("餐饮", 1000, "2026-03-01", "2026-03-31")

        upsert.assert_called_once_with("餐飲", 1000, "2026-03-01", "2026-03-31")

    def test_check_budget_rejects_reversed_period(self) -> None:
        with self.assertRaisesRegex(ValueError, "after period end"):
            check_budget("2026-03-31", "2026-03-01", "餐飲")

    def test_zero_budget_with_spending_is_over_budget(self) -> None:
        budget = {
            "category": "餐飲",
            "amount": 0,
            "period_start": "2026-03-01",
            "period_end": "2026-03-31",
        }
        with patch("tools.budget_tools.get_budget", return_value=budget), patch(
            "tools.budget_tools.sum_expenses",
            return_value=1,
        ):
            result = check_budget("2026-03-01", "2026-03-31", "餐飲")

        self.assertEqual(result["remaining"], -1)
        self.assertEqual(result["status"], "over")

    def test_check_budget_without_category_aggregates_all_expenses(self) -> None:
        budgets = [
            {
                "category": "其他",
                "amount": 7000,
                "period_start": "2026-12-01",
                "period_end": "2026-12-31",
            }
        ]
        with patch(
            "tools.budget_tools.get_budgets_for_period",
            return_value=budgets,
        ), patch("tools.budget_tools.sum_all_expenses", return_value=6820):
            result = check_budget("2026-12-01", "2026-12-31")

        self.assertEqual(result["category"], "全部分類")
        self.assertEqual(result["budget"], 7000)
        self.assertEqual(result["spent"], 6820)
        self.assertEqual(result["remaining"], 180)

    def test_total_budget_takes_precedence_over_category_budgets(self) -> None:
        total_budget = {
            "category": "總預算",
            "amount": 9000,
            "period_start": "2026-12-01",
            "period_end": "2026-12-31",
        }
        with patch(
            "tools.budget_tools.get_budgets_for_period",
            return_value=[
                total_budget,
                {
                    "category": "其他",
                    "amount": 7000,
                    "period_start": "2026-12-01",
                    "period_end": "2026-12-31",
                },
            ],
        ), patch("tools.budget_tools.sum_all_expenses", return_value=6820):
            result = check_budget("2026-12-01", "2026-12-31")

        self.assertEqual(result["category"], "總預算")
        self.assertEqual(result["budget"], 9000)
        self.assertEqual(result["remaining"], 2180)

    def test_check_budget_keeps_explicit_category_scoped(self) -> None:
        budget = {
            "category": "餐飲",
            "amount": 1000,
            "period_start": "2026-12-01",
            "period_end": "2026-12-31",
        }
        with patch("tools.budget_tools.get_budget", return_value=budget), patch(
            "tools.budget_tools.sum_expenses",
            return_value=300,
        ) as category_sum, patch("tools.budget_tools.sum_all_expenses") as total_sum:
            result = check_budget("2026-12-01", "2026-12-31", "餐飲")

        category_sum.assert_called_once_with("餐飲", "2026-12-01", "2026-12-31")
        total_sum.assert_not_called()
        self.assertEqual(result["spent"], 300)
