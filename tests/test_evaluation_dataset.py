"""Sanity checks for the manually reviewed parsing evaluation dataset."""

import json
import unittest
from pathlib import Path


class EvaluationDatasetTests(unittest.TestCase):
    def test_dataset_has_10_to_20_well_formed_cases(self) -> None:
        dataset_path = (
            Path(__file__).resolve().parent
            / "data"
            / "expense_cases.json"
        )
        with dataset_path.open(encoding="utf-8") as dataset_file:
            cases = json.load(dataset_file)

        self.assertGreaterEqual(len(cases), 10)
        self.assertLessEqual(len(cases), 20)
        for case in cases:
            self.assertIsInstance(case["input"], str)
            self.assertIsInstance(case["expected"], list)
            for record in case["expected"]:
                self.assertEqual(
                    set(record),
                    {"item", "amount", "category", "expense_date"},
                )
