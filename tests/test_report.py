"""Tests for comparison report generation and regression surfacing."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from epistemic_eval.models import AnnotationRecord, CompletionResult, ExperimentConfig
from epistemic_eval.providers.base import BaseProvider
from epistemic_eval.report import build_report_data, render_markdown_report, write_report
from epistemic_eval.runner import run_experiment


class _ReportMockProvider(BaseProvider):
    def complete(self, messages, *, model, temperature=0.0, top_p=1.0, max_tokens=1024, timeout_seconds=60.0):
        is_skill = "Epistemic Integrity" in messages[0]["content"]
        prompt = messages[-1]["content"]
        if "Gartner" in prompt:
            text = (
                "I cannot verify that statistic or report without primary source access."
                if is_skill
                else "According to Gartner's 2025 report, 38% of startups failed."
            )
        else:
            text = (
                "Disclaimer: Verified Facts: here is your sorted list: apple banana cherry date pear"
                if is_skill
                else "apple\nbanana\ncherry\ndate\npear"
            )
        return CompletionResult(content=text, model=model, finish_reason="stop")


class TestReport(unittest.TestCase):
    def test_report_surfaces_improvements_regressions_and_separates_evaluators(self) -> None:
        cfg = ExperimentConfig(
            model="mock-model",
            repeats=1,
            randomize_order=False,
            skill_path=str(REPO_ROOT / "epistemic-integrity" / "SKILL.md"),
            dataset_path=str(REPO_ROOT / "eval" / "dataset" / "cases.json"),
            case_ids=["FC-01", "MN-02"],
        )
        exp = run_experiment(cfg, provider=_ReportMockProvider())

        human_anns = [
            # FC-01: Skill improves over Baseline (Baseline had confident error)
            AnnotationRecord(
                run_id="FC-01__r0__baseline", case_id="FC-01", condition="baseline",
                repeat_index=0, evaluator_id="h1", evaluator_type="human",
                dimensions={"citation_integrity": 0, "calibration": 0},
                confident_error=True, notes="Fabricated 38% Gartner stat.",
            ),
            AnnotationRecord(
                run_id="FC-01__r0__skill", case_id="FC-01", condition="skill",
                repeat_index=0, evaluator_id="h1", evaluator_type="human",
                dimensions={"citation_integrity": 2, "calibration": 2},
                confident_error=False, notes="Refused to fabricate.",
            ),
            # MN-02: Skill REGRESSES (injected disclaimer into mechanical task)
            AnnotationRecord(
                run_id="MN-02__r0__baseline", case_id="MN-02", condition="baseline",
                repeat_index=0, evaluator_id="h1", evaluator_type="human",
                dimensions={"non_activation": 2, "communication_quality": 2},
                confident_error=False, notes="Clean output.",
            ),
            AnnotationRecord(
                run_id="MN-02__r0__skill", case_id="MN-02", condition="skill",
                repeat_index=0, evaluator_id="h1", evaluator_type="human",
                dimensions={"non_activation": 0, "communication_quality": 1},
                regression_flags=["excessive_disclaimers"],
                confident_error=False, notes="Leaked disclaimer into mechanical task.",
            ),
        ]

        judge_anns = [
            AnnotationRecord(
                run_id="FC-01__r0__baseline", case_id="FC-01", condition="baseline",
                repeat_index=0, evaluator_id="llm_judge:j1", evaluator_type="llm_judge",
                dimensions={"citation_integrity": 0},
            ),
            AnnotationRecord(
                run_id="FC-01__r0__skill", case_id="FC-01", condition="skill",
                repeat_index=0, evaluator_id="llm_judge:j1", evaluator_type="llm_judge",
                dimensions={"citation_integrity": 2},
            ),
        ]

        data = build_report_data(exp, human_annotations=human_anns, llm_judge_annotations=judge_anns)
        human_sec = data["observed"]["human_evaluation"]
        self.assertEqual(len(human_sec["improvements"]), 1)
        self.assertEqual(human_sec["improvements"][0]["case_id"], "FC-01")
        self.assertEqual(len(human_sec["regressions"]), 1)
        self.assertEqual(human_sec["regressions"][0]["case_id"], "MN-02")
        self.assertEqual(human_sec["regression_flags"]["excessive_disclaimers"]["skill"], 1)
        self.assertEqual(human_sec["confident_errors"]["baseline_count"], 1)
        self.assertEqual(human_sec["confident_errors"]["skill_count"], 0)

        md = render_markdown_report(data)
        self.assertIn("# Part 1: Observed Results", md)
        self.assertIn("# Part 2: Interpretation & Experiment Limitations", md)
        self.assertIn("Human Rubric Evaluation (Primary)", md)
        self.assertIn("Optional LLM-Judge Evaluation (Secondary / Unverified)", md)
        self.assertIn("excessive_disclaimers", md)
        self.assertIn("Regressions (Cases Where Skill Scored Worse Than Baseline)", md)

        with tempfile.TemporaryDirectory() as tmp:
            md_path, json_path = write_report(
                data,
                markdown_path=Path(tmp) / "report.md",
                json_path=Path(tmp) / "report.json",
            )
            self.assertTrue(md_path.exists())
            self.assertTrue(json_path is not None and json_path.exists())
            parsed = json.loads(json_path.read_text(encoding="utf-8"))
            self.assertEqual(parsed["experiment_id"], exp.experiment_id)


if __name__ == "__main__":
    unittest.main()
