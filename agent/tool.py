"""Tool registration, dispatch, and LLM-facing schemas."""

from collections.abc import Callable
from typing import Any

from tools.categories import CATEGORIES, TOTAL_BUDGET_CATEGORY

def _function_schema(
    name: str,
    description: str,
    properties: dict[str, object],
    required: list[str],
) -> dict[str, object]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required,
                "additionalProperties": False,
            },
        },
    }


EXPENSE_TOOL_SCHEMA = _function_schema(
    "record_expense",
    "記錄一筆必要欄位完整的日常消費。",
    {
        "item": {"type": "string", "description": "消費品項"},
        "amount": {"type": "integer", "minimum": 1, "description": "大於零的消費金額"},
        "category": {
            "type": "string",
            "enum": list(CATEGORIES),
            "description": "消費分類，必須使用清單中的標準分類",
        },
        "expense_date": {
            "type": "string",
            "description": "消費日期，格式為 YYYY-MM-DD",
        },
        "note": {"type": "string", "description": "選填備註"},
    },
    ["item", "amount", "category", "expense_date"],
)

RECORD_EXPENSES_TOOL_SCHEMA = _function_schema(
    "record_expenses",
    "一次記錄使用者輸入中的所有消費；每筆消費都必須包含，不可漏記。",
    {
        "expenses": {
            "type": "array",
            "minItems": 1,
            "maxItems": 20,
            "items": {
                "type": "object",
                "properties": {
                    "item": {"type": "string", "description": "消費品項"},
                    "amount": {
                        "type": "integer",
                        "minimum": 1,
                        "description": "大於零的消費金額",
                    },
                    "category": {
                        "type": "string",
                        "enum": list(CATEGORIES),
                        "description": "消費分類，必須使用清單中的標準分類",
                    },
                    "expense_date": {
                        "type": "string",
                        "description": "消費日期，格式為 YYYY-MM-DD",
                    },
                    "note": {"type": "string", "description": "選填備註"},
                },
                "required": ["item", "amount", "category", "expense_date"],
                "additionalProperties": False,
            },
        }
    },
    ["expenses"],
)

BUDGET_TOOL_SCHEMA = _function_schema(
    "set_budget",
    "設定或更新指定分類及日期區間的預算上限。",
    {
        "category": {
            "type": "string",
            "enum": [*CATEGORIES, TOTAL_BUDGET_CATEGORY],
            "description": "預算分類；整體預算使用「總預算」",
        },
        "amount": {
            "type": "integer",
            "minimum": 0,
            "description": "預算上限，非負整數",
        },
        "period_start": {"type": "string", "description": "開始日期 YYYY-MM-DD"},
        "period_end": {"type": "string", "description": "結束日期 YYYY-MM-DD"},
    },
    ["category", "amount", "period_start", "period_end"],
)

CHECK_BUDGET_TOOL_SCHEMA = _function_schema(
    "check_budget",
    "查詢指定分類的預算；省略分類時查詢所有分類的整體預算與支出。總預算請使用「總預算」分類。",
    {
        "category": {
            "type": "string",
            "enum": [*CATEGORIES, TOTAL_BUDGET_CATEGORY],
            "description": "選填標準分類；省略時查整體預算",
        },
        "period_start": {"type": "string", "description": "開始日期 YYYY-MM-DD"},
        "period_end": {"type": "string", "description": "結束日期 YYYY-MM-DD"},
    },
    ["period_start", "period_end"],
)

QUERY_EXPENSES_TOOL_SCHEMA = _function_schema(
    "query_expenses",
    "查詢指定日期區間的消費明細，可選擇限定分類。",
    {
        "period_start": {"type": "string", "description": "開始日期 YYYY-MM-DD"},
        "period_end": {"type": "string", "description": "結束日期 YYYY-MM-DD"},
        "category": {
            "type": "string",
            "enum": list(CATEGORIES),
            "description": "選填標準消費分類",
        },
        "limit": {
            "type": "integer",
            "minimum": 1,
            "maximum": 500,
            "description": "最多回傳筆數，預設 100",
        },
    },
    ["period_start", "period_end"],
)

EXPENSE_SUMMARY_TOOL_SCHEMA = _function_schema(
    "get_expense_summary",
    "統計指定日期區間的總消費與分類小計。",
    {
        "period_start": {"type": "string", "description": "開始日期 YYYY-MM-DD"},
        "period_end": {"type": "string", "description": "結束日期 YYYY-MM-DD"},
        "category": {
            "type": "string",
            "enum": list(CATEGORIES),
            "description": "選填標準消費分類",
        },
    },
    ["period_start", "period_end"],
)

TOOL_SCHEMAS = [
    EXPENSE_TOOL_SCHEMA,
    RECORD_EXPENSES_TOOL_SCHEMA,
    BUDGET_TOOL_SCHEMA,
    CHECK_BUDGET_TOOL_SCHEMA,
    QUERY_EXPENSES_TOOL_SCHEMA,
    EXPENSE_SUMMARY_TOOL_SCHEMA,
]


class ToolRegistry:
    """Store executable tools that can be selected by the agent."""

    def __init__(self) -> None:
        self._tools: dict[str, Callable[..., Any]] = {}

    def register(self, name: str, function: Callable[..., Any]) -> None:
        """Register a callable under a stable tool name."""
        if not name:
            raise ValueError("Tool name cannot be empty.")
        self._tools[name] = function

    def call(self, name: str, **arguments: Any) -> Any:
        """Execute a registered tool and surface unknown-tool errors."""
        try:
            function = self._tools[name]
        except KeyError as exc:
            raise ValueError(f"Unknown tool: {name}") from exc
        return function(**arguments)

    def names(self) -> tuple[str, ...]:
        """Return registered tool names."""
        return tuple(self._tools)
