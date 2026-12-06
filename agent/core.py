"""Agent orchestration and conversation flow."""

import json
from datetime import date
from typing import Any

from agent.llm_client import OpenAICompatibleClient
from agent.prompt import SYSTEM_PROMPT
from agent.tool import TOOL_SCHEMAS, ToolRegistry
from tools.budget_tools import check_budget, set_budget
from tools.expense_tools import (
    get_expense_summary,
    query_expenses,
    record_expense,
    record_expenses,
)

MAX_TOOL_CALLS = 20
MAX_HISTORY_MESSAGES = 10


class SmartBudgetAgent:
    """Coordinate user input, LLM parsing, tools, and response formatting."""

    def __init__(
        self,
        llm_client: OpenAICompatibleClient | None = None,
        tool_registry: ToolRegistry | None = None,
    ) -> None:
        self.llm = llm_client or OpenAICompatibleClient()
        self.tools = tool_registry or ToolRegistry()
        self._history: list[dict[str, str]] = []
        if not self.tools.names():
            self.tools.register("record_expense", record_expense)
            self.tools.register("record_expenses", record_expenses)
            self.tools.register("set_budget", set_budget)
            self.tools.register("check_budget", check_budget)
            self.tools.register("query_expenses", query_expenses)
            self.tools.register("get_expense_summary", get_expense_summary)

    def handle(self, user_input: str) -> str:
        """Process one user message and execute its selected Tool Calls."""
        user_input = user_input.strip()
        if not user_input:
            return "請輸入記帳內容或查詢指令。"

        system_prompt = (
            f"{SYSTEM_PROMPT}\n今天日期是 {date.today().isoformat()}。"
            "若使用者未提供日期，請使用今天日期。"
        )
        current_user_message = {"role": "user", "content": user_input}
        response = self.llm.create_chat_completion(
            messages=[
                {"role": "system", "content": system_prompt},
                *self._history,
                current_user_message,
            ],
            tools=TOOL_SCHEMAS,
        )
        message = self._get_message(response)
        tool_calls = message.get("tool_calls")
        if not tool_calls:
            content = message.get("content")
            if not isinstance(content, str) or not content.strip():
                raise ValueError("LLM response contains neither a tool call nor text.")
            result = content.strip()
        else:
            if not isinstance(tool_calls, list) or len(tool_calls) > MAX_TOOL_CALLS:
                raise ValueError(
                    f"This version supports between 1 and {MAX_TOOL_CALLS} Tool Calls."
                )
            result = self._execute_tool_calls(tool_calls)

        self._remember(current_user_message, result)
        return result

    def _execute_tool_calls(self, tool_calls: list[Any]) -> str:
        results: list[str] = []
        for tool_call in tool_calls:
            name, arguments = self._get_tool_call(tool_call)
            try:
                result = self.tools.call(name, **arguments)
            except TypeError as exc:
                results.append(self._format_tool_error(name, exc))
            except ValueError as exc:
                if "No budget is configured" in str(exc):
                    results.append("尚未設定該分類或整體預算與日期區間的預算。")
                else:
                    results.append(f"無法執行 {name}：{exc}")
            else:
                results.append(self._format_result(name, result))
        return "\n".join(results)

    @staticmethod
    def _format_tool_error(name: str, error: TypeError) -> str:
        if name == "record_expense":
            return "記帳資料不完整，請補充品項、金額、分類與日期。"
        if name in {"set_budget", "check_budget"}:
            return "預算資料不完整，請補充日期區間；設定預算時也需提供分類與金額。"
        if name in {"query_expenses", "get_expense_summary"}:
            return "查詢資料不完整，請補充日期區間。"
        return f"無法執行 {name}：{error}"

    def _remember(self, user_message: dict[str, str], assistant_message: str) -> None:
        self._history.extend(
            [user_message, {"role": "assistant", "content": assistant_message}]
        )
        self._history = self._history[-MAX_HISTORY_MESSAGES:]

    @staticmethod
    def _get_message(response: dict[str, Any]) -> dict[str, Any]:
        choices = response.get("choices")
        if not isinstance(choices, list) or not choices:
            raise ValueError("LLM response does not contain choices.")
        first_choice = choices[0]
        if not isinstance(first_choice, dict):
            raise ValueError("LLM response contains an invalid choice.")
        message = first_choice.get("message")
        if not isinstance(message, dict):
            raise ValueError("LLM response does not contain a valid message.")
        return message

    @staticmethod
    def _get_tool_call(tool_call: Any) -> tuple[str, dict[str, Any]]:
        if not isinstance(tool_call, dict):
            raise ValueError("LLM returned an invalid Tool Call.")
        function = tool_call.get("function")
        if not isinstance(function, dict):
            raise ValueError("Tool Call does not contain a function.")
        name = function.get("name")
        raw_arguments = function.get("arguments")
        if not isinstance(name, str):
            raise ValueError("Tool Call contains invalid name or arguments.")
        if isinstance(raw_arguments, str):
            try:
                arguments = json.loads(raw_arguments)
            except json.JSONDecodeError as exc:
                raise ValueError("Tool Call arguments are not valid JSON.") from exc
        elif isinstance(raw_arguments, dict):
            arguments = raw_arguments
        else:
            raise ValueError("Tool Call arguments must be a JSON object.")
        if not isinstance(arguments, dict):
            raise ValueError("Tool Call arguments must be a JSON object.")
        return name, arguments

    @staticmethod
    def _format_result(name: str, result: Any) -> str:
        if name == "record_expense" and isinstance(result, dict):
            return SmartBudgetAgent._format_expenses([result])
        if name == "record_expenses" and isinstance(result, list):
            return SmartBudgetAgent._format_expenses(result)
        if name in {"set_budget", "check_budget"} and isinstance(result, dict):
            prefix = "預算已設定。" if name == "set_budget" else "預算狀態："
            return prefix + "\n" + SmartBudgetAgent._format_budget(result)
        if name == "query_expenses" and isinstance(result, list):
            if not result:
                return "指定期間沒有消費紀錄。"
            return "消費明細：\n" + "\n".join(
                f"- {row['expense_date']} {row['category']}："
                f"{row['item']}，{row['amount']} 元"
                for row in result
            )
        if name == "get_expense_summary" and isinstance(result, dict):
            lines = [
                f"消費總計 {result['total_amount']} 元，共 {result['count']} 筆。"
            ]
            for category in result["categories"]:
                lines.append(
                    f"- {category['category']}：{category['total_amount']} 元"
                    f"（{category['count']} 筆）"
                )
            return "\n".join(lines)
        raise ValueError(f"Tool {name} returned an invalid result.")

    @staticmethod
    def _format_expenses(expenses: list[Any]) -> str:
        if not expenses or not all(isinstance(expense, dict) for expense in expenses):
            raise ValueError("Expense Tool returned an invalid result.")

        total_amount = sum(int(expense["amount"]) for expense in expenses)
        if len(expenses) == 1:
            expense = expenses[0]
            lines = [
                f"已記錄：{expense['item']}，{expense['amount']} 元。"
                f"（編號：{expense['id']}）"
            ]
        else:
            lines = [f"已記錄 {len(expenses)} 筆消費，共計 {total_amount} 元："]
            lines.extend(
                f"- {expense['item']}，{expense['amount']} 元"
                for expense in expenses
            )

        alerts: dict[tuple[str, str, str], dict[str, Any]] = {}
        for expense in expenses:
            for alert in expense.get("budget_alerts", []):
                key = (
                    alert["category"],
                    alert["period_start"],
                    alert["period_end"],
                )
                alerts[key] = alert
        lines.extend(SmartBudgetAgent._format_budget(alert) for alert in alerts.values())
        return "\n".join(lines)

    @staticmethod
    def _format_budget(result: Any) -> str:
        if not isinstance(result, dict):
            raise ValueError("Budget Tool returned an invalid result.")
        state = result["status"]
        details = (
            f"{result['category']}（{result['period_start']} 至 "
            f"{result['period_end']}）：已用 {result['spent']} / "
            f"{result['budget']} 元，剩餘 {result['remaining']} 元"
            f"（{result['percentage']}%）。"
        )
        if state == "over":
            return "預算警示：已超出預算。" + details
        if state == "warning":
            return "預算提醒：已達警戒線。" + details
        return details
