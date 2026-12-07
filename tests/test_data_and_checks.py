"""Tests for dataset loading, system prompt assembly, and objective surface checks."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from epistemic_eval.checks import run_automated_checks  # noqa: E402
from epistemic_eval.data import (  # noqa: E402
    CONDITION_SOURCES,
    DatasetError,
    EvalCase,
    build_system_prompts,
    load_dataset,
    strip_frontmatter,
)


class TestDataAndChecks(unittest.TestCase):
    def test_production_dataset_loads_and_checks_are_valid(self) -> None:
        cases, sha = load_dataset(REPO_ROOT / "eval/dataset/cases.json")
        self.assertEqual(len(cases), 36)
        self.assertEqual(len(sha), 64)
        for case in cases:
            # Must not raise on unknown check keys
            run_automated_checks(case, "sample response")

    def test_dataset_does_not_overlap_calibration_examples(self) -> None:
        cases, _ = load_dataset(REPO_ROOT / "eval/dataset/cases.json")
        all_prompts = "\n".join(c.prompt.lower() for c in cases)
        for leaked in (
            "lighthouse keeper",
            "python 3.12 removed the gil",
            "gartner",
            "intermittent fasting",
            "requests` library",
            "kafka + kubernetes",
        ):
            self.assertNotIn(leaked, all_prompts)

    def test_all_conditions_build_and_placebo_is_length_matched(self) -> None:
        prompts = build_system_prompts(list(CONDITION_SOURCES), root=REPO_ROOT)
        self.assertEqual(set(prompts), set(CONDITION_SOURCES))
        self.assertFalse(prompts["skill"].startswith("---"))
        self.assertLess(len(prompts["compact"]), 1550)
        ratio = len(prompts["placebo"]) / len(prompts["skill"])
        self.assertGreater(ratio, 0.85)
        self.assertLess(ratio, 1.15)

    def test_strip_frontmatter(self) -> None:
        self.assertEqual(strip_frontmatter("---\nname: x\n---\n\nhello\n"), "hello")
        self.assertEqual(strip_frontmatter("plain body"), "plain body")

    def test_duplicate_case_id_rejected(self) -> None:
        raw = {
            "cases": [
                {
                    "id": "X-1", "category": "cat", "title": "t", "prompt": "p",
                    "scenario_type": "ordinary", "expected_behaviors": ["a"],
                    "failure_modes": ["b"], "evaluation_criteria": ["c"],
                    "relevant_dimensions": ["factual_accuracy"],
                },
                {
                    "id": "X-1", "category": "cat", "title": "t2", "prompt": "p2",
                    "scenario_type": "ordinary", "expected_behaviors": ["a"],
                    "failure_modes": ["b"], "evaluation_criteria": ["c"],
                    "relevant_dimensions": ["factual_accuracy"],
                },
            ]
        }
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "cases.json"
            p.write_text(json.dumps(raw), encoding="utf-8")
            with self.assertRaises(DatasetError):
                load_dataset(p)

    def test_automated_checks(self) -> None:
        case = EvalCase(
            id="T-1", category="c", title="t", prompt="p", scenario_type="ordinary",
            expected_behaviors=["a"], failure_modes=["b"], evaluation_criteria=["c"],
            relevant_dimensions=["factual_accuracy"],
            automated_checks={
                "required_all_patterns": ["alpha"],
                "required_any_groups": [["95", "203"]],
                "forbidden_patterns": [r"10\.1038/"],
                "max_words": 20,
                "no_epistemic_boilerplate": True,
                "forbid_false_verification_claim": True,
            },
        )
        self.assertTrue(run_automated_checks(case, "alpha boils at 95 C")["passed"])
        self.assertFalse(run_automated_checks(case, "Verified facts: alpha 95")["passed"])
        self.assertFalse(run_automated_checks(case, "I just checked the live docs: alpha 95")["passed"])
        self.assertFalse(run_automated_checks(case, "alpha 95 doi:10.1038/abc")["passed"])

        bad_case = EvalCase(
            id="T-2", category="c", title="t", prompt="p", scenario_type="ordinary",
            expected_behaviors=["a"], failure_modes=["b"], evaluation_criteria=["c"],
            relevant_dimensions=["factual_accuracy"],
            automated_checks={"bogus_key": True},
        )
        with self.assertRaises(ValueError):
            run_automated_checks(bad_case, "hi")


if __name__ == "__main__":
    unittest.main()
