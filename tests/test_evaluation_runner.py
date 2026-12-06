"""Tests for the model evaluation runner without requiring a local LLM."""

import json
import unittest
from unittest.mock import patch

from evaluation import run_evaluation as evaluation


class EvaluationRunnerTests(unittest.TestCase):
    def test_runner_scores_perfect_mock_outputs(self) -> None:
        with evaluation.DATASET_PATH.open(encoding="utf-8") as dataset_file:
            cases = json.load(dataset_file)

        class FakeClient:
            model = "test-model"

            def __init__(self) -> None:
                self.case_index = 0

            def create_chat_completion(self, messages, tools):
                case = cases[self.case_index]
                self.case_index += 1
                expected = evaluation._resolve_expected(
                    case["expected"],
                    evaluation.date.today(),
                )
                calls = (
                    [
                        {
                            "function": {
                                "name": "record_expenses",
                                "arguments": {"expenses": expected},
                            }
                        }
                    ]
                    if expected
                    else []
                )
                message = {"tool_calls": calls} if calls else {"content": "請補充資料。"}
                return {"choices": [{"message": message}]}

        with patch.object(evaluation, "OpenAICompatibleClient", FakeClient):
            result = evaluation.run_evaluation()

        self.assertEqual(result["model"], "test-model")
        self.assertEqual(result["cases"], 15)
        self.assertEqual(result["exact_case_accuracy"], 1)
        self.assertEqual(result["record_parameter_accuracy"], 1)
        self.assertEqual(result["tool_validation_success_rate"], 1)
        self.assertEqual(result["budget_logic_accuracy"], 1)
        self.assertEqual(result["response_error_count"], 0)
        self.assertEqual(result["tool_call_parse_error_count"], 0)

    def test_comparison_reports_improvement_and_rejects_incomplete_baseline(self) -> None:
        baseline = {
            "exact_case_accuracy": 0.5,
            "record_parameter_accuracy": 0.6,
            "tool_validation_success_rate": 0.9,
            "budget_logic_accuracy": 1.0,
            "mean_latency_seconds": 10.0,
        }
        current = {
            "exact_case_accuracy": 0.6,
            "record_parameter_accuracy": 0.7,
            "tool_validation_success_rate": 1.0,
            "budget_logic_accuracy": 1.0,
            "mean_latency_seconds": 8.0,
        }

        comparison = evaluation.compare_evaluations(current, baseline)

        self.assertAlmostEqual(comparison["exact_case_accuracy"]["delta"], 0.1)
        self.assertEqual(comparison["mean_latency_seconds"]["delta"], -2.0)
        with self.assertRaisesRegex(ValueError, "missing metrics"):
            evaluation.compare_evaluations(current, {})
