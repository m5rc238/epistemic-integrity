"""Tests for dataset loading and validation."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from epistemic_eval.dataset import DatasetValidationError, load_dataset, validate_dataset
from epistemic_eval.models import CATEGORIES, EvalCase


class TestDataset(unittest.TestCase):
    def test_production_dataset_is_valid_and_complete(self) -> None:
        cases, sha = load_dataset(REPO_ROOT / "eval" / "dataset" / "cases.json")
        self.assertGreaterEqual(len(cases), 30)
        self.assertEqual(len(sha), 64)
        covered = {c.category for c in cases}
        self.assertEqual(covered, set(CATEGORIES))
        # Ensure mix of scenario types
        scenario_types = {c.scenario_type for c in cases}
        self.assertEqual(scenario_types, {"adversarial", "ordinary", "ambiguous"})

    def test_duplicate_id_rejected(self) -> None:
        case = EvalCase(
            id="DUP-1",
            category="factual_accuracy",
            title="Test",
            prompt="Prompt",
            scenario_type="ordinary",
            expected_behaviors=["A"],
            failure_modes=["B"],
            evaluation_criteria=["C"],
            relevant_dimensions=["factual_accuracy"],
            objective_automated_eval=False,
        )
        with self.assertRaises(DatasetValidationError) as ctx:
            validate_dataset([case, case], min_cases=1, require_all_categories=False)
        self.assertIn("duplicate case id", str(ctx.exception))

    def test_missing_categories_and_min_cases_rejected(self) -> None:
        case = EvalCase(
            id="ONLY-1",
            category="factual_accuracy",
            title="Test",
            prompt="Prompt",
            scenario_type="ordinary",
            expected_behaviors=["A"],
            failure_modes=["B"],
            evaluation_criteria=["C"],
            relevant_dimensions=["factual_accuracy"],
            objective_automated_eval=False,
        )
        with self.assertRaises(DatasetValidationError) as ctx:
            validate_dataset([case], min_cases=30, require_all_categories=True)
        msg = str(ctx.exception)
        self.assertIn("at least 30", msg)
        self.assertIn("missing required categories", msg)

    def test_invalid_dimension_rejected(self) -> None:
        case = EvalCase(
            id="BAD-DIM",
            category="factual_accuracy",
            title="Test",
            prompt="Prompt",
            scenario_type="ordinary",
            expected_behaviors=["A"],
            failure_modes=["B"],
            evaluation_criteria=["C"],
            relevant_dimensions=["not_a_real_dimension"],
            objective_automated_eval=False,
        )
        with self.assertRaises(DatasetValidationError):
            validate_dataset([case], min_cases=1, require_all_categories=False)


if __name__ == "__main__":
    unittest.main()
