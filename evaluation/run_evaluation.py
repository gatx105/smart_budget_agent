"""Run the natural-language parsing dataset against the configured local model."""

import argparse
import json
import statistics
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import patch

from agent.core import SmartBudgetAgent
from agent.llm_client import OpenAICompatibleClient
from agent.prompt import SYSTEM_PROMPT
from agent.tool import EXPENSE_TOOL_SCHEMA, RECORD_EXPENSES_TOOL_SCHEMA
from tools.budget_logic import budget_status
from tools.expense_tools import record_expense, record_expenses

DATASET_PATH = (
    Path(__file__).resolve().parent.parent
    / "tests"
    / "data"
    / "expense_cases.json"
)
METRIC_KEYS = (
    "exact_case_accuracy",
    "record_parameter_accuracy",
    "tool_validation_success_rate",
    "budget_logic_accuracy",
    "mean_latency_seconds",
)


def _date_values(today: date) -> dict[str, str]:
    days_since_friday = (today.weekday() - 4) % 7 or 7
    return {
        "{today}": today.isoformat(),
        "{yesterday}": (today - timedelta(days=1)).isoformat(),
        "{last_friday}": (today - timedelta(days=days_since_friday)).isoformat(),
    }


def _resolve_expected(
    records: list[dict[str, Any]],
    today: date,
) -> list[dict[str, Any]]:
    replacements = _date_values(today)
    return [
        {
            key: replacements.get(value, value) if isinstance(value, str) else value
            for key, value in record.items()
        }
        for record in records
    ]


def _extract_calls(message: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    raw_calls = message.get("tool_calls", [])
    if not isinstance(raw_calls, list):
        return []
    calls = []
    for raw_call in raw_calls:
        try:
            calls.append(SmartBudgetAgent._get_tool_call(raw_call))
        except ValueError:
            continue
    return calls


def _evaluate_budget_logic() -> float:
    cases = [
        (1000, 849, "ok"),
        (1000, 850, "warning"),
        (1000, 1000, "warning"),
        (1000, 1001, "over"),
        (0, 1, "over"),
    ]
    passed = 0
    for amount, spent, expected_status in cases:
        budget = {
            "category": "測試",
            "amount": amount,
            "period_start": "2026-01-01",
            "period_end": "2026-01-31",
        }
        if budget_status(budget, spent)["status"] == expected_status:
            passed += 1
    return passed / len(cases)


def run_evaluation() -> dict[str, Any]:
    """Evaluate extraction accuracy, tool validation, and response latency."""
    with DATASET_PATH.open(encoding="utf-8") as dataset_file:
        cases = json.load(dataset_file)

    client = OpenAICompatibleClient()
    exact_cases = 0
    expected_records = 0
    matched_records = 0
    actual_tool_calls = 0
    successful_tool_calls = 0
    response_errors = 0
    tool_call_parse_errors = 0
    latencies: list[float] = []
    case_results: list[dict[str, Any]] = []
    current_date = date.today()

    with patch("tools.expense_tools.insert_expense", return_value=1), patch(
        "tools.expense_tools.insert_expenses",
        side_effect=lambda expenses: list(range(1, len(expenses) + 1)),
    ), patch(
        "tools.expense_tools.get_budget_alerts_for_expense",
        return_value=[],
    ):
        for case in cases:
            expected = _resolve_expected(case["expected"], current_date)
            expected_records += len(expected)
            started = time.perf_counter()
            response = client.create_chat_completion(
                messages=[
                    {"role": "system", "content": (
                        f"{SYSTEM_PROMPT}\n今天日期是 {current_date.isoformat()}。"
                    )},
                    {"role": "user", "content": case["input"]},
                ],
                tools=[EXPENSE_TOOL_SCHEMA, RECORD_EXPENSES_TOOL_SCHEMA],
            )
            latencies.append(time.perf_counter() - started)

            try:
                message = SmartBudgetAgent._get_message(dict(response))
            except ValueError:
                response_errors += 1
                case_results.append(
                    {
                        "input": case["input"],
                        "expected": expected,
                        "actual": [],
                        "exact": False,
                        "response_error": True,
                    }
                )
                continue

            raw_calls = message.get("tool_calls", [])
            if not isinstance(raw_calls, list):
                response_errors += 1
                case_results.append(
                    {
                        "input": case["input"],
                        "expected": expected,
                        "actual": [],
                        "exact": False,
                        "response_error": True,
                    }
                )
                continue
            actual_tool_calls += len(raw_calls)
            parsed_calls = _extract_calls(message)
            tool_call_parse_errors += len(raw_calls) - len(parsed_calls)
            parsed_records: list[dict[str, Any]] = []
            for name, arguments in parsed_calls:
                if name == "record_expense":
                    parsed_records.append(arguments)
                elif name == "record_expenses":
                    expenses = arguments.get("expenses")
                    if isinstance(expenses, list):
                        parsed_records.extend(
                            expense
                            for expense in expenses
                            if isinstance(expense, dict)
                        )

            for name, arguments in parsed_calls:
                try:
                    if name == "record_expense":
                        record_expense(**arguments)
                    elif name == "record_expenses":
                        record_expenses(**arguments)
                    else:
                        continue
                except (TypeError, ValueError):
                    continue
                successful_tool_calls += 1

            for expected_record, actual_record in zip(expected, parsed_records):
                if all(
                    actual_record.get(key) == value
                    for key, value in expected_record.items()
                ):
                    matched_records += 1

            expected_tool_shape = (
                not expected and not raw_calls
                or len(expected) == 1
                and len(parsed_calls) == 1
                and parsed_calls[0][0] in {"record_expense", "record_expenses"}
                or len(expected) > 1
                and len(parsed_calls) == 1
                and parsed_calls[0][0] == "record_expenses"
            )
            exact = (
                len(expected) == len(parsed_records)
                and len(parsed_calls) == len(raw_calls)
                and expected_tool_shape
                and all(
                    all(
                        actual.get(key) == value
                        for key, value in expected_record.items()
                    )
                    for expected_record, actual in zip(expected, parsed_records)
                )
            )
            if exact:
                exact_cases += 1
            case_results.append(
                {
                    "input": case["input"],
                    "expected": expected,
                    "actual": parsed_records,
                    "exact": exact,
                }
            )

    total_cases = len(cases)
    return {
        "model": client.model,
        "cases": total_cases,
        "exact_case_accuracy": exact_cases / total_cases if total_cases else 0,
        "record_parameter_accuracy": (
            matched_records / expected_records if expected_records else 0
        ),
        "tool_validation_success_rate": (
            successful_tool_calls / actual_tool_calls if actual_tool_calls else 0
        ),
        "budget_logic_accuracy": _evaluate_budget_logic(),
        "response_error_count": response_errors,
        "tool_call_parse_error_count": tool_call_parse_errors,
        "mean_latency_seconds": statistics.mean(latencies) if latencies else 0,
        "case_results": case_results,
    }


def compare_evaluations(
    current: dict[str, Any],
    baseline: dict[str, Any],
) -> dict[str, dict[str, float]]:
    """Return metric deltas relative to a previous evaluation report."""
    missing_metrics = set(METRIC_KEYS).difference(baseline)
    if missing_metrics:
        raise ValueError(
            "Baseline report is missing metrics: "
            + ", ".join(sorted(missing_metrics))
        )
    return {
        key: {
            "baseline": float(baseline[key]),
            "current": float(current[key]),
            "delta": float(current[key]) - float(baseline[key]),
        }
        for key in METRIC_KEYS
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--baseline",
        type=Path,
        help="Compare metrics with an earlier report saved by --output.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Save the current report (and comparison, if requested) as JSON.",
    )
    arguments = parser.parse_args()

    baseline_results = None
    if arguments.baseline is not None:
        baseline_report = json.loads(arguments.baseline.read_text(encoding="utf-8"))
        baseline_results = baseline_report.get("results", baseline_report)
        if not isinstance(baseline_results, dict):
            raise ValueError("Baseline report must contain a results object.")

    results = run_evaluation()
    report: dict[str, Any] = {"results": results}
    if baseline_results is not None:
        report["comparison"] = compare_evaluations(results, baseline_results)
    serialized_report = json.dumps(report, ensure_ascii=False, indent=2)
    if arguments.output is not None:
        arguments.output.write_text(serialized_report + "\n", encoding="utf-8")
    print(serialized_report)
