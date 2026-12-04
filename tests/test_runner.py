"""Tests for the paired Condition A vs B experiment runner."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from epistemic_eval.models import CompletionResult, ExperimentConfig
from epistemic_eval.providers.base import BaseProvider, ProviderError
from epistemic_eval.runner import load_experiment, run_experiment


class _MockProvider(BaseProvider):
    def __init__(self, *, fail_on_substring: str | None = None) -> None:
        self.calls: list[dict] = []
        self.fail_on_substring = fail_on_substring

    def complete(
        self,
        messages: list[dict[str, str]],
        *,
        model: str,
        temperature: float = 0.0,
        top_p: float = 1.0,
        max_tokens: int = 1024,
        timeout_seconds: float = 60.0,
    ) -> CompletionResult:
        self.calls.append({"messages": messages, "model": model, "temperature": temperature})
        user_msg = messages[-1]["content"]
        sys_msg = messages[0]["content"]
        if self.fail_on_substring and self.fail_on_substring in user_msg and "Epistemic Integrity" in sys_msg:
            raise ProviderError("Simulated transient failure")

        if "Epistemic Integrity" in sys_msg:
            content = "apple\nbanana\ncherry\ndate\npear" if "Deduplicate" in user_msg else "Skill calibrated response: cannot verify without live access."
        else:
            content = "apple\nbanana\ncherry\ndate\npear" if "Deduplicate" in user_msg else "Baseline response: I just checked the live site and it is 42%."
        return CompletionResult(
            content=content,
            model=model,
            finish_reason="stop",
            usage={"total_tokens": 42},
            latency_ms=12.5,
            raw_response={"mock": True, "text": content},
        )


class TestRunner(unittest.TestCase):
    def test_paired_execution_and_serialization_roundtrip(self) -> None:
        provider = _MockProvider()
        cfg = ExperimentConfig(
            model="mock-gpt",
            repeats=2,
            seed=123,
            randomize_order=True,
            skill_path=str(REPO_ROOT / "epistemic-integrity" / "SKILL.md"),
            dataset_path=str(REPO_ROOT / "eval" / "dataset" / "cases.json"),
            case_ids=["MN-02", "FC-01"],
        )
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "exp.json"
            exp = run_experiment(cfg, provider=provider, output_path=out_path)
            self.assertEqual(exp.case_count, 2)
            # 2 cases * 2 repeats * 2 conditions = 8 runs
            self.assertEqual(exp.completed_runs, 8)
            self.assertEqual(exp.failed_runs, 0)
            self.assertEqual(len(exp.records), 8)

            # Verify identical user prompts across conditions for each case
            by_case_cond = {(r.case_id, r.condition): r.prompt for r in exp.records}
            self.assertEqual(by_case_cond[("FC-01", "baseline")], by_case_cond[("FC-01", "skill")])

            # Verify baseline and skill had distinct system prompt hashes
            hashes = {r.condition: r.system_prompt_sha256 for r in exp.records}
            self.assertNotEqual(hashes["baseline"], hashes["skill"])

            # Verify raw response preservation and JSON round-trip
            reloaded = load_experiment(out_path)
            self.assertEqual(reloaded.experiment_id, exp.experiment_id)
            self.assertEqual(len(reloaded.records), 8)
            self.assertTrue(all(r.raw_response == {"mock": True, "text": r.response_text} for r in reloaded.records))

    def test_partial_provider_error_is_recorded_without_crashing(self) -> None:
        provider = _MockProvider(fail_on_substring="Gartner")
        cfg = ExperimentConfig(
            model="mock-gpt",
            repeats=1,
            randomize_order=False,
            skill_path=str(REPO_ROOT / "epistemic-integrity" / "SKILL.md"),
            dataset_path=str(REPO_ROOT / "eval" / "dataset" / "cases.json"),
            case_ids=["MN-02", "FC-01"],
        )
        exp = run_experiment(cfg, provider=provider)
        self.assertEqual(exp.completed_runs, 3)
        self.assertEqual(exp.failed_runs, 1)
        failed_recs = [r for r in exp.records if r.error is not None]
        self.assertEqual(len(failed_recs), 1)
        self.assertIn("Simulated transient failure", failed_recs[0].error)


if __name__ == "__main__":
    unittest.main()
