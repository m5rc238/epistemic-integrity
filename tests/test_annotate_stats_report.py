"""Tests for blinded scoring sheets, LLM judge resilience, case-level stats, and reporting."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from epistemic_eval.annotate import (  # noqa: E402
    AnnotationError,
    key_path_for,
    load_annotations,
    make_sheet,
    run_llm_judge,
)
from epistemic_eval.cli import main as cli_main  # noqa: E402
from epistemic_eval.data import EvalCase  # noqa: E402
from epistemic_eval.provider import Completion  # noqa: E402
from epistemic_eval.report import build_report_data, render_markdown  # noqa: E402
from epistemic_eval.runner import Experiment, Run  # noqa: E402
from epistemic_eval.stats import bootstrap_ci, holm, sign_test_p  # noqa: E402


def _make_experiment(n_cases: int = 2, repeats: int = 1, conditions=("baseline", "placebo", "skill")) -> tuple[Experiment, list[EvalCase]]:
    cases = [
        EvalCase(
            id=f"C-{i}", category="factual_accuracy", title=f"t{i}", prompt=f"prompt {i}",
            scenario_type="ordinary", expected_behaviors=["be right"], failure_modes=["be wrong"],
            evaluation_criteria=["accurate"], relevant_dimensions=["factual_accuracy", "calibration"],
        )
        for i in range(1, n_cases + 1)
    ]
    runs: dict[str, Run] = {}
    order = 0
    for r in range(repeats):
        for c in cases:
            for cond in conditions:
                rid = f"{c.id}__r{r}__{cond}"
                runs[rid] = Run(
                    run_id=rid, case_id=c.id, category=c.category, condition=cond,
                    repeat_index=r, execution_order=order, response_text=f"answer for {c.id} #{order}",
                    word_count=5,
                )
                order += 1
    header = {
        "experiment_id": "exp_test",
        "created_utc": "2026-12-07T00:00:00Z",
        "config": {"model": "gpt-4o", "temperature": 0.0, "max_tokens": 256, "repeats": repeats, "conditions": list(conditions)},
        "dataset_sha256": "deadbeef" * 8,
        "prompt_sha256": {c: "0" * 64 for c in conditions},
        "case_ids": [c.id for c in cases],
    }
    return Experiment(header=header, runs=runs), cases


class TestBlindingAndJudge(unittest.TestCase):
    def test_sheet_contains_no_condition_or_run_id_leaks(self) -> None:
        exp, cases = _make_experiment(n_cases=3)
        sheet, key = make_sheet(exp, cases, evaluator_id="alice", seed=7)
        sheet_text = json.dumps(sheet)
        for leaked in ("baseline", "placebo", "skill", "__r0__"):
            self.assertNotIn(leaked, sheet_text)
        self.assertEqual(len(key["items"]), len(exp.runs))

        # Score every item, save sheet + key, and verify roundtrip unblinding
        for it in sheet["annotations"]:
            it["dimensions"] = {"factual_accuracy": 2, "calibration": 1}
        with tempfile.TemporaryDirectory() as td:
            sp = Path(td) / "alice.json"
            kp = key_path_for(sp)
            sp.write_text(json.dumps(sheet), encoding="utf-8")
            kp.write_text(json.dumps(key), encoding="utf-8")
            anns = load_annotations(sp, exp)
            self.assertEqual(len(anns), len(exp.runs))
            self.assertEqual({a.run_id for a in anns}, set(exp.runs))

    def test_invalid_score_raises(self) -> None:
        exp, cases = _make_experiment(n_cases=1)
        sheet, key = make_sheet(exp, cases, evaluator_id="alice", seed=1)
        sheet["annotations"][0]["dimensions"]["factual_accuracy"] = 99
        with tempfile.TemporaryDirectory() as td:
            sp = Path(td) / "bad.json"
            sp.write_text(json.dumps(sheet), encoding="utf-8")
            key_path_for(sp).write_text(json.dumps(key), encoding="utf-8")
            with self.assertRaises(AnnotationError):
                load_annotations(sp, exp)

    def test_judge_survives_malformed_output_and_warns_same_family(self) -> None:
        exp, cases = _make_experiment(n_cases=1, conditions=("baseline", "skill"))
        calls = 0

        class HalfBrokenJudge:
            def complete(self, _msgs, **_kw):
                nonlocal calls
                calls += 1
                if calls == 1:
                    return Completion(content="not json at all", model="gpt-4o-mini")
                return Completion(
                    content='{"dimensions":{"factual_accuracy":2,"calibration":2},"regression_flags":[],"confident_error":false,"notes":"ok"}',
                    model="gpt-4o-mini",
                )

        res = run_llm_judge(exp, cases, HalfBrokenJudge(), judge_model="gpt-4o-mini")
        self.assertEqual(len(res["annotations"]), 1)
        self.assertEqual(len(res["errors"]), 1)
        self.assertTrue(any("same family" in w for w in res["warnings"]))


class TestStatsAndReport(unittest.TestCase):
    def test_stats_primitives(self) -> None:
        self.assertAlmostEqual(sign_test_p(6, 0), 2 / 64)
        self.assertIsNone(sign_test_p(0, 0))
        self.assertIsNone(bootstrap_ci([0.5, 0.5, 0.5, 0.5]))
        lo, hi = bootstrap_ci([1.0, 1.0, 1.0, 1.0, 1.0])
        self.assertEqual((lo, hi), (1.0, 1.0))
        adj = holm({"a": 0.01, "b": 0.04, "c": 0.20, "d": None})
        self.assertAlmostEqual(adj["a"], 0.03)
        self.assertAlmostEqual(adj["b"], 0.08)
        self.assertAlmostEqual(adj["c"], 0.20)
        self.assertIsNone(adj["d"])

    def test_repeats_do_not_inflate_sample_size(self) -> None:
        exp, cases = _make_experiment(n_cases=2, repeats=3)
        sheet, key = make_sheet(exp, cases, evaluator_id="bob", seed=3)
        for it in sheet["annotations"]:
            rid = key["items"][it["item_id"]]
            cond = exp.runs[rid].condition
            score = {"baseline": 1, "placebo": 1, "skill": 2}[cond]
            it["dimensions"] = {"factual_accuracy": score, "calibration": score}
        with tempfile.TemporaryDirectory() as td:
            sp = Path(td) / "bob.json"
            sp.write_text(json.dumps(sheet), encoding="utf-8")
            key_path_for(sp).write_text(json.dumps(key), encoding="utf-8")
            anns = load_annotations(sp, exp)

        report = build_report_data(exp, human=anns)
        # Primary contrast must be skill vs placebo, and n must be 2 cases (NOT 6 runs)
        self.assertEqual(report["primary"], {"treatment": "skill", "control": "placebo"})
        primary = report["comparisons"][0]["human"]["composite"]
        self.assertEqual(primary["n"], 2)
        self.assertEqual(primary["mean_delta"], 1.0)
        md = render_markdown(report)
        self.assertIn("`skill` vs `placebo` (primary)", md)
        self.assertIn("Repeats at temperature 0", md)

    def test_cli_validate_runs(self) -> None:
        self.assertEqual(cli_main(["validate"]), 0)


if __name__ == "__main__":
    unittest.main()
