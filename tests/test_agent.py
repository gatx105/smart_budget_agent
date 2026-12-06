"""Tests for parsing compatible Tool Call argument shapes."""

import unittest
from unittest.mock import patch

from agent.core import MAX_HISTORY_MESSAGES, SmartBudgetAgent
from agent.tool import ToolRegistry


class AgentToolCallTests(unittest.TestCase):
    def test_budget_overview_tool_call_can_omit_category(self) -> None:
        class FakeLLM:
            category_is_optional = False
            last_user_message = ""

            def create_chat_completion(self, messages, tools):
                self.last_user_message = messages[-1]["content"]
                check_budget_schema = next(
                    tool for tool in tools
                    if tool["function"]["name"] == "check_budget"
                )
                self.category_is_optional = (
                    "category"
                    not in check_budget_schema["function"]["parameters"]["required"]
                )
                return {
                    "choices": [
                        {
                            "message": {
                                "tool_calls": [
                                    {
                                        "function": {
                                            "name": "check_budget",
                                            "arguments": {
                                                "period_start": "2026-12-01",
                                                "period_end": "2026-12-31",
                                            },
                                        }
                                    }
                                ]
                            }
                        }
                    ]
                }

        llm = FakeLLM()
        agent = SmartBudgetAgent(llm_client=llm)
        with patch(
            "tools.budget_tools.get_budgets_for_period",
            return_value=[
                {
                    "category": "其他",
                    "amount": 7000,
                    "period_start": "2026-12-01",
                    "period_end": "2026-12-31",
                }
            ],
        ), patch("tools.budget_tools.sum_all_expenses", return_value=6820):
            response = agent.handle("這個月的預算還有多少")

        self.assertTrue(llm.category_is_optional)
        self.assertEqual(llm.last_user_message, "這個月的預算還有多少")
        self.assertIn("全部分類", response)
        self.assertIn("已用 6820 / 7000 元，剩餘 180 元", response)

    def test_parses_tool_arguments_as_json_text(self) -> None:
        tool_call = {
            "function": {
                "name": "record_expense",
                "arguments": '{"item": "午餐", "amount": 120}',
            }
        }

        self.assertEqual(
            SmartBudgetAgent._get_tool_call(tool_call),
            ("record_expense", {"item": "午餐", "amount": 120}),
        )

    def test_missing_expense_fields_asks_user_for_details(self) -> None:
        class FakeLLM:
            def create_chat_completion(self, messages, tools):
                return {
                    "choices": [
                        {
                            "message": {
                                "tool_calls": [
                                    {
                                        "function": {
                                            "name": "record_expense",
                                            "arguments": {"item": "午餐"},
                                        }
                                    }
                                ]
                            }
                        }
                    ]
                }

        agent = SmartBudgetAgent(llm_client=FakeLLM())

        response = agent.handle("幫我記午餐")

        self.assertIn("請補充品項、金額、分類與日期", response)

    def test_record_tool_response_includes_automatic_budget_alert(self) -> None:
        class FakeLLM:
            def create_chat_completion(self, messages, tools):
                return {
                    "choices": [
                        {
                            "message": {
                                "tool_calls": [
                                    {
                                        "function": {
                                            "name": "record_expenses",
                                            "arguments": {
                                                "expenses": [
                                                    {
                                                        "item": "午餐",
                                                        "amount": 100,
                                                        "category": "餐飲",
                                                        "expense_date": "2026-03-01",
                                                    }
                                                ]
                                            },
                                        }
                                    }
                                ]
                            }
                        }
                    ]
                }

        alert = {
            "category": "餐飲",
            "budget": 1000,
            "spent": 850,
            "remaining": 150,
            "percentage": 85.0,
            "status": "warning",
            "period_start": "2026-03-01",
            "period_end": "2026-03-31",
        }
        agent = SmartBudgetAgent(llm_client=FakeLLM())

        with patch("tools.expense_tools.insert_expenses", return_value=[4]), patch(
            "tools.expense_tools.get_budget_alerts_for_expense",
            return_value=[alert],
        ):
            response = agent.handle("午餐 100 元")

        self.assertIn("已記錄：午餐，100 元", response)
        self.assertIn("預算提醒：已達警戒線", response)

    def test_handles_multiple_expense_calls_and_keeps_short_history(self) -> None:
        class FakeLLM:
            def __init__(self) -> None:
                self.requests = []
                self.responses = [
                    {
                        "choices": [
                            {
                                "message": {
                                    "tool_calls": [
                                        {
                                            "function": {
                                                "name": "record_expenses",
                                                "arguments": {
                                                    "expenses": [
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
                                                },
                                            },
                                        }
                                    ]
                                }
                            }
                        ]
                    },
                    *[
                        {"choices": [{"message": {"content": "收到。"}}]}
                        for _ in range(5)
                    ],
                ]

            def create_chat_completion(self, messages, tools):
                self.requests.append({"messages": messages, "tools": tools})
                return self.responses.pop(0)

        calls = []
        registry = ToolRegistry()

        def fake_record_expenses(expenses):
            results = []
            for arguments in expenses:
                calls.append(arguments)
                results.append(
                    {
                        "id": len(calls),
                        **arguments,
                        "budget_alerts": [],
                    }
                )
            return results

        registry.register("record_expenses", fake_record_expenses)
        llm = FakeLLM()
        agent = SmartBudgetAgent(llm_client=llm, tool_registry=registry)

        result = agent.handle("早上咖啡 65，搭捷運 25")
        for _ in range(5):
            agent.handle("繼續")

        self.assertIn("已記錄 2 筆消費，共計 90 元", result)
        self.assertIn("咖啡，65 元", result)
        self.assertIn("捷運，25 元", result)
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(llm.requests[1]["messages"]), 4)
        self.assertLessEqual(len(agent._history), MAX_HISTORY_MESSAGES)

    def test_parses_tool_arguments_as_object(self) -> None:
        tool_call = {
            "function": {
                "name": "record_expense",
                "arguments": {"item": "午餐", "amount": 120},
            }
        }

        self.assertEqual(
            SmartBudgetAgent._get_tool_call(tool_call),
            ("record_expense", {"item": "午餐", "amount": 120}),
        )
