"""OpenAI-compatible chat completions provider using Python stdlib only."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Any, Callable

from epistemic_eval.models import CompletionResult
from epistemic_eval.providers.base import BaseProvider, ProviderError

TransportFn = Callable[[urllib.request.Request, float], Any]


def _default_transport(request: urllib.request.Request, timeout: float) -> Any:
    return urllib.request.urlopen(request, timeout=timeout)


class OpenAICompatibleProvider(BaseProvider):
    """Calls any OpenAI-compatible /chat/completions HTTP endpoint."""

    def __init__(
        self,
        *,
        api_base: str = "https://api.openai.com/v1",
        api_key_env: str = "EPISTEMIC_EVAL_API_KEY",
        api_key: str | None = None,
        extra_headers: dict[str, str] | None = None,
        transport: TransportFn | None = None,
    ) -> None:
        self.api_base = api_base.rstrip("/")
        self.api_key_env = api_key_env
        self._explicit_api_key = api_key
        self.extra_headers = dict(extra_headers or {})
        self._transport = transport or _default_transport

    def _resolve_api_key(self) -> str:
        if self._explicit_api_key is not None:
            return self._explicit_api_key
        key = os.environ.get(self.api_key_env) or os.environ.get("OPENAI_API_KEY")
        if not key:
            raise ProviderError(
                f"Missing API key. Set environment variable {self.api_key_env!r} "
                "(or 'OPENAI_API_KEY')."
            )
        return key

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
        api_key = self._resolve_api_key()
        url = f"{self.api_base}/chat/completions"
        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "top_p": top_p,
            "max_tokens": max_tokens,
        }
        body_bytes = json.dumps(payload).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            **self.extra_headers,
        }
        request = urllib.request.Request(url, data=body_bytes, headers=headers, method="POST")

        start = time.perf_counter()
        try:
            with self._transport(request, timeout_seconds) as resp:
                raw_bytes = resp.read()
        except urllib.error.HTTPError as exc:
            err_body = ""
            try:
                err_body = exc.read().decode("utf-8", errors="replace")[:500]
            except Exception:
                pass
            raise ProviderError(f"HTTP {exc.code} from {url}: {err_body}") from exc
        except urllib.error.URLError as exc:
            raise ProviderError(f"Network error calling {url}: {exc.reason}") from exc
        except TimeoutError as exc:
            raise ProviderError(f"Request to {url} timed out after {timeout_seconds}s") from exc
        except OSError as exc:
            raise ProviderError(f"Transport error calling {url}: {exc}") from exc

        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)

        try:
            parsed = json.loads(raw_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ProviderError(f"Malformed JSON response from {url}: {exc}") from exc

        if not isinstance(parsed, dict):
            raise ProviderError(f"Expected JSON object from {url}, got {type(parsed).__name__}.")

        choices = parsed.get("choices")
        if not isinstance(choices, list) or not choices:
            raise ProviderError(f"Response from {url} missing non-empty 'choices' list.")

        first = choices[0]
        message = first.get("message") if isinstance(first, dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str):
            raise ProviderError(f"Response from {url} missing string 'choices[0].message.content'.")

        return CompletionResult(
            content=content,
            model=str(parsed.get("model", model)),
            finish_reason=first.get("finish_reason"),
            usage=dict(parsed.get("usage") or {}),
            latency_ms=latency_ms,
            raw_response=parsed,
        )
