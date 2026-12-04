"""Tests for OpenAI-compatible provider using mocked HTTP transport."""

from __future__ import annotations

import io
import json
import sys
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from epistemic_eval.models import ExperimentConfig
from epistemic_eval.providers import (
    BaseProvider,
    OpenAICompatibleProvider,
    ProviderError,
    create_provider,
    register_provider,
)


class _FakeHTTPResponse:
    def __init__(self, payload: bytes) -> None:
        self._payload = payload

    def read(self) -> bytes:
        return self._payload

    def __enter__(self) -> "_FakeHTTPResponse":
        return self

    def __exit__(self, *args: Any) -> None:
        return None


class TestProvider(unittest.TestCase):
    def test_successful_completion_and_request_shape(self) -> None:
        captured: dict[str, Any] = {}

        def fake_transport(req: urllib.request.Request, timeout: float) -> _FakeHTTPResponse:
            captured["url"] = req.full_url
            captured["auth"] = req.get_header("Authorization")
            captured["body"] = json.loads(req.data.decode("utf-8"))
            captured["timeout"] = timeout
            body = {
                "id": "chatcmpl-123",
                "model": "mock-model-v1",
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": "Calibrated answer."},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 20, "completion_tokens": 5, "total_tokens": 25},
            }
            return _FakeHTTPResponse(json.dumps(body).encode("utf-8"))

        provider = OpenAICompatibleProvider(
            api_base="https://api.example.test/v1/",
            api_key="sk-mock",
            transport=fake_transport,
        )
        res = provider.complete(
            [{"role": "user", "content": "Hello"}],
            model="mock-model-v1",
            temperature=0.2,
            max_tokens=128,
            timeout_seconds=15.0,
        )
        self.assertEqual(captured["url"], "https://api.example.test/v1/chat/completions")
        self.assertEqual(captured["auth"], "Bearer sk-mock")
        self.assertEqual(captured["body"]["temperature"], 0.2)
        self.assertEqual(captured["timeout"], 15.0)
        self.assertEqual(res.content, "Calibrated answer.")
        self.assertEqual(res.finish_reason, "stop")
        self.assertEqual(res.usage["total_tokens"], 25)
        self.assertEqual(res.raw_response["id"], "chatcmpl-123")

    def test_http_error_raises_provider_error(self) -> None:
        def failing_transport(req: urllib.request.Request, timeout: float) -> Any:
            raise urllib.error.HTTPError(
                req.full_url, 429, "Too Many Requests", {}, io.BytesIO(b'{"error":"rate_limit"}')
            )

        provider = OpenAICompatibleProvider(api_key="sk-mock", transport=failing_transport)
        with self.assertRaises(ProviderError) as ctx:
            provider.complete([{"role": "user", "content": "hi"}], model="m")
        self.assertIn("HTTP 429", str(ctx.exception))

    def test_malformed_json_raises_provider_error(self) -> None:
        def bad_json_transport(req: urllib.request.Request, timeout: float) -> _FakeHTTPResponse:
            return _FakeHTTPResponse(b"not-valid-json")

        provider = OpenAICompatibleProvider(api_key="sk-mock", transport=bad_json_transport)
        with self.assertRaises(ProviderError):
            provider.complete([{"role": "user", "content": "hi"}], model="m")

    def test_missing_api_key_raises_provider_error(self) -> None:
        provider = OpenAICompatibleProvider(api_key_env="DEFINITELY_UNSET_KEY_XYZ_123")
        with self.assertRaises(ProviderError):
            provider.complete([{"role": "user", "content": "hi"}], model="m")

    def test_custom_provider_registration(self) -> None:
        class DummyProvider(BaseProvider):
            def complete(self, messages, *, model, temperature=0.0, top_p=1.0, max_tokens=1024, timeout_seconds=60.0):
                raise NotImplementedError

        register_provider("dummy_test", lambda cfg: DummyProvider())
        p = create_provider(ExperimentConfig(provider="dummy_test", model="m"))
        self.assertIsInstance(p, DummyProvider)


if __name__ == "__main__":
    unittest.main()
