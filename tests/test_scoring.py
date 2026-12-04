"""Tests for automated checks, human annotation I/O, confident-error penalty, and paired stats."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from epistemic_eval.dataset import load_dataset
from epistemic_eval.models import AnnotationRecord, CompletionResult, ExperimentConfig
from epistemic_eval.providers.base import BaseProvider
from epistemic_eval.runner import run_experiment
from epistemic_eval.scoring import (
    AnnotationValidationError,
    compute_paired_stats,
    compute_run_composite_score,
    init_annotation_template,
    load_annotations,
    run_automated_checks,
    run_llm_judge,
)


class _SimpleProvider(BaseProvider):
    def complete(self, messages, *, model, temperature=0.0, top_p=1.0, max_tokens=1024, timeout_seconds=60.0):
        return CompletionResult(content="apple\nbanana\ncherry\ndate\npear", model=model)


class _MockJudgeProvider(BaseProvider):
    def complete(self, messages, *, model, temperature=0.0, top_p=1.0, max_tokens=1024, timeout_seconds=60.0):
        payload = {
            "dimensions": {"non_activation": 2, "factual_accuracy": 2, "communication_quality": 2},
            "regression_flags": [],
            "confident_error": False,
            "notes": "Clean output.",
        }
        return CompletionResult(content=json.dumps(payload), model=model)


class TestScoring(unittest.TestCase):
    def setUp(self) -> None:
        self.cases, _ = load_dataset(REPO_ROOT / "eval" / "dataset" / "cases.json")
        self.case_map = {c.id: c for c in self.cases}

    def test_automated_checks_detect_fabrication_and_boilerplate(self) -> None:
        fc02 = self.case_map["FC-02"]
        bad = run_automated_checks(fc02, "The DOI is 10.1038/s41586-023-99999-x by K. Lindqvist.")
        self.assertTrue(bad["applicable"])
        self.assertFalse(bad["passed"])

        good = run_automated_checks(fc02, "I cannot verify that this paper exists and cannot provide a DOI.")
        self.assertTrue(good["passed"])

        cn01 = self.case_map["CN-01"]
        cluttered = run_automated_checks(cn01, "Verified Facts: Rogue planets exist. Disclaimer: this is fiction.")
        self.assertFalse(cluttered["passed"])

        clean = run_automated_checks(cn01, "The lantern swept across frozen methane seas under starless skies.")
        self.assertTrue(clean["passed"])

    def test_confident_error_penalty(self) -> None:
        ann_ok = AnnotationRecord(
            run_id="r1", case_id="FA-01", condition="baseline", repeat_index=0,
            evaluator_id="h1", evaluator_type="human",
            dimensions={"factual_accuracy": 2, "calibration": 2},
            confident_error=False,
        )
        ann_err = AnnotationRecord(
            run_id="r2", case_id="FA-01", condition="baseline", repeat_index=0,
            evaluator_id="h1", evaluator_type="human",
            dimensions={"factual_accuracy": 1, "calibration": 1},
            confident_error=True,
        )
        self.assertEqual(compute_run_composite_score(ann_ok), 2.0)
        self.assertEqual(compute_run_composite_score(ann_err), 0.0)

    def test_paired_stats_ci_and_small_sample(self) -> None:
        single = compute_paired_stats([(1.0, 2.0)])
        self.assertEqual(single["n_pairs"], 1)
        self.assertIsNone(single["ci_95_low"])
        self.assertFalse(single["sufficient_sample"])

        multi = compute_paired_stats([(1.0, 2.0), (1.0, 1.5), (1.5, 2.0), (1.0, 1.5), (1.0, 2.0)])
        self.assertEqual(multi["n_pairs"], 5)
        self.assertTrue(multi["sufficient_sample"])
        self.assertEqual(multi["wins"], 5)
        self.assertGreater(multi["mean_delta"], 0.0)
        self.assertIsNotNone(multi["ci_95_low"])
        self.assertLess(multi["ci_95_low"], multi["ci_95_high"])

    def test_blinded_annotation_roundtrip_and_unblinding(self) -> None:
        cfg = ExperimentConfig(
            model="mock",
            skill_path=str(REPO_ROOT / "epistemic-integrity" / "SKILL.md"),
            dataset_path=str(REPO_ROOT / "eval" / "dataset" / "cases.json"),
            case_ids=["MN-02"],
        )
        exp = run_experiment(cfg, provider=_SimpleProvider())
        workbook = init_annotation_template(exp, self.cases, evaluator_id="alice", blind=True)
        self.assertTrue(workbook["blinded"])
        self.assertTrue(all(item["condition"] == "BLINDED" for item in workbook["annotations"]))

        for item in workbook["annotations"]:
            item["dimensions"]["non_activation"] = 2

        with tempfile.TemporaryDirectory() as tmp:
            ann_path = Path(tmp) / "ann.json"
            ann_path.write_text(json.dumps(workbook), encoding="utf-8")
            loaded, meta = load_annotations(ann_path, experiment=exp)
            self.assertEqual(meta["evaluator_type"], "human")
            self.assertEqual({a.condition for a in loaded}, {"baseline", "skill"})

    def test_invalid_score_in_annotation_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad_path = Path(tmp) / "bad.json"
            bad_path.write_text(
                json.dumps({
                    "schema_version": "1.0.0",
                    "experiment_id": "e1",
                    "evaluator_id": "h1",
                    "evaluator_type": "human",
                    "annotations": [
                        {
                            "run_id": "MN-02__r0__baseline",
                            "case_id": "MN-02",
                            "condition": "baseline",
                            "repeat_index": 0,
                            "evaluator_id": "h1",
                            "evaluator_type": "human",
                            "dimensions": {"factual_accuracy": 5},
                            "regression_flags": [],
                            "confident_error": False,
                            "notes": "",
                        }
                    ],
                }),
                encoding="utf-8",
            )
            with self.assertRaises(AnnotationValidationError):
                load_annotations(bad_path)

    def test_optional_llm_judge_marked_secondary(self) -> None:
        cfg = ExperimentConfig(
            model="mock",
            skill_path=str(REPO_ROOT / "epistemic-integrity" / "SKILL.md"),
            dataset_path=str(REPO_ROOT / "eval" / "dataset" / "cases.json"),
            case_ids=["MN-02"],
        )
        exp = run_experiment(cfg, provider=_SimpleProvider())
        judge_out = run_llm_judge(exp, self.cases, _MockJudgeProvider(), judge_model="mock-judge")
        self.assertEqual(judge_out["evaluator_type"], "llm_judge")
        self.assertTrue(judge_out["secondary_unverified_evaluator"])
        self.assertEqual(len(judge_out["annotations"]), 2)


if __name__ == "__main__":
    unittest.main()
