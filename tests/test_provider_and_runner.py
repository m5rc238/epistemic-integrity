"""Tests for the stdlib HTTP provider (retries, key isolation, reasoning mode) and JSONL runner."""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from epistemic_eval.data import EvalCase  # noqa: E402
from epistemic_eval.provider import Completion, Provider, ProviderError  # noqa: E402
from epistemic_eval.runner import load_experiment, run_experiment  # noqa: E402


class _FakeHTTPResp:
    def __init__(self, body: dict) -> None:
        self._raw = json.dumps(body).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class TestProvider(unittest.TestCase):
    def test_no_silent_fallback_to_openai_api_key(self) -> None:
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "sk-secret"}, clear=True):
            with self.assertRaises(ProviderError):
                Provider(api_base="https://other.example/v1", api_key_env="EPISTEMIC_EVAL_API_KEY")

    def test_retries_on_429_and_succeeds(self) -> None:
        calls = 0
        sleeps: list[float] = []

        def transport(_req, _timeout):
            nonlocal calls
            calls += 1
            if calls < 3:
                raise urllib.error.HTTPError("https://x", 429, "rate limit", {}, io.BytesIO(b"slow down"))
            return _FakeHTTPResp({"model": "m", "choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}]})

        prov = Provider(api_base="https://api.example/v1", api_key="k", transport=transport, sleep=sleeps.append)
        res = prov.complete([{"role": "user", "content": "hi"}], model="m")
        self.assertEqual(res.content, "ok")
        self.assertEqual(calls, 3)
        self.assertEqual(sleeps, [1, 2])

    def test_no_retry_on_400(self) -> None:
        calls = 0

        def transport(_req, _timeout):
            nonlocal calls
            calls += 1
            raise urllib.error.HTTPError("https://x", 400, "bad request", {}, io.BytesIO(b"nope"))

        prov = Provider(api_base="https://api.example/v1", api_key="k", transport=transport, sleep=lambda _: None)
        with self.assertRaises(ProviderError):
            prov.complete([{"role": "user", "content": "hi"}], model="m")
        self.assertEqual(calls, 1)

    def test_reasoning_model_and_seed_payload(self) -> None:
        captured: list[dict] = []

        def transport(req, _timeout):
            captured.append(json.loads(req.data.decode("utf-8")))
            return _FakeHTTPResp({"model": "o3", "choices": [{"message": {"content": "done"}}]})

        prov = Provider(api_base="https://api.example/v1", api_key="k", reasoning_model=True, transport=transport)
        prov.complete([{"role": "user", "content": "hi"}], model="o3", max_tokens=256, seed=7)
        self.assertNotIn("temperature", captured[0])
        self.assertNotIn("max_tokens", captured[0])
        self.assertEqual(captured[0]["max_completion_tokens"], 256)
        self.assertEqual(captured[0]["seed"], 7)


class TestRunner(unittest.TestCase):
    def _cases(self) -> list[EvalCase]:
        return [
            EvalCase(
                id="C-1", category="factual_accuracy", title="t1", prompt="p1",
                scenario_type="ordinary", expected_behaviors=["a"], failure_modes=["b"],
                evaluation_criteria=["c"], relevant_dimensions=["factual_accuracy"],
            ),
            EvalCase(
                id="C-2", category="factual_accuracy", title="t2", prompt="p2",
                scenario_type="ordinary", expected_behaviors=["a"], failure_modes=["b"],
                evaluation_criteria=["c"], relevant_dimensions=["factual_accuracy"],
            ),
        ]

    def test_incremental_jsonl_and_resume_retries_failures(self) -> None:
        fail_once = True
        calls: list[str] = []

        class FlakyProvider:
            def complete(self, messages, **_kw):
                nonlocal fail_once
                tag = f"{messages[0]['content']}|{messages[1]['content']}"
                calls.append(tag)
                if fail_once and "p2" in tag and "skill" in tag:
                    fail_once = False
                    raise ProviderError("boom")
                return Completion(content=f"reply to {tag}", model="fake")

        cfg = {
            "model": "fake", "temperature": 0.0, "max_tokens": 128,
            "repeats": 1, "seed": 1, "api_seed": None, "randomize": False, "timeout": 10.0,
        }
        prompts = {"baseline": "base", "placebo": "placebo", "skill": "skill"}
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "exp.jsonl"
            exp1 = run_experiment(
                cases=self._cases(), dataset_sha256="abc", system_prompts=prompts,
                provider=FlakyProvider(), config=cfg, output_path=out,
            )
            self.assertEqual(sum(r.ok for r in exp1.runs.values()), 5)
            self.assertEqual(sum(not r.ok for r in exp1.runs.values()), 1)

            # Refuses to overwrite without resume=True
            with self.assertRaises(FileExistsError):
                run_experiment(
                    cases=self._cases(), dataset_sha256="abc", system_prompts=prompts,
                    provider=FlakyProvider(), config=cfg, output_path=out, resume=False,
                )

            # Resuming retries only the 1 failed run
            calls.clear()
            exp2 = run_experiment(
                cases=self._cases(), dataset_sha256="abc", system_prompts=prompts,
                provider=FlakyProvider(), config=cfg, output_path=out, resume=True,
            )
            self.assertEqual(len(calls), 1)
            self.assertEqual(sum(r.ok for r in exp2.runs.values()), 6)
            reloaded = load_experiment(out)
            self.assertEqual(len(reloaded.runs), 6)


if __name__ == "__main__":
    unittest.main()
