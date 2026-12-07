"""Minimal OpenAI-compatible /chat/completions client (stdlib only) with retries."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable

RETRYABLE_HTTP = {408, 409, 429, 500, 502, 503, 504}

Transport = Callable[[urllib.request.Request, float], Any]


class ProviderError(RuntimeError):
    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


@dataclass
class Completion:
    content: str
    model: str
    finish_reason: str | None = None
    usage: dict[str, Any] = field(default_factory=dict)
    latency_ms: float = 0.0


def _urlopen(request: urllib.request.Request, timeout: float) -> Any:
    return urllib.request.urlopen(request, timeout=timeout)


class Provider:
    """Calls an OpenAI-compatible endpoint.

    The API key is read only from `api_key_env` (no silent fallback to other
    variables, so a key is never sent to an endpoint it wasn't meant for).
    """

    def __init__(
        self,
        *,
        api_base: str,
        api_key_env: str = "EPISTEMIC_EVAL_API_KEY",
        api_key: str | None = None,
        reasoning_model: bool = False,
        max_retries: int = 4,
        transport: Transport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not api_base.startswith(("http://", "https://")):
            raise ProviderError(f"api_base must start with http:// or https://, got {api_base!r}")
        self.api_base = api_base.rstrip("/")
        self.api_key = api_key if api_key is not None else os.environ.get(api_key_env, "")
        if not self.api_key:
            raise ProviderError(f"Missing API key: set environment variable {api_key_env!r}.")
        self.reasoning_model = reasoning_model
        self.max_retries = max_retries
        self._transport = transport or _urlopen
        self._sleep = sleep

    def complete(
        self,
        messages: list[dict[str, str]],
        *,
        model: str,
        temperature: float = 0.0,
        max_tokens: int = 1024,
        seed: int | None = None,
        timeout: float = 60.0,
    ) -> Completion:
        payload: dict[str, Any] = {"model": model, "messages": messages}
        if self.reasoning_model:
            # Reasoning models reject temperature and use max_completion_tokens.
            payload["max_completion_tokens"] = max_tokens
        else:
            payload["temperature"] = temperature
            payload["max_tokens"] = max_tokens
        if seed is not None:
            payload["seed"] = seed  # best-effort; many backends ignore it

        attempt = 0
        while True:
            try:
                return self._once(payload, timeout)
            except ProviderError as exc:
                if not exc.retryable or attempt >= self.max_retries:
                    raise
                self._sleep(min(2 ** attempt, 30))
                attempt += 1

    def _once(self, payload: dict[str, Any], timeout: float) -> Completion:
        url = f"{self.api_base}/chat/completions"
        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"},
            method="POST",
        )
        start = time.perf_counter()
        try:
            with self._transport(request, timeout) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as exc:
            body = ""
            try:
                body = exc.read().decode("utf-8", errors="replace")[:500]
            except Exception:
                pass
            raise ProviderError(f"HTTP {exc.code}: {body}", retryable=exc.code in RETRYABLE_HTTP) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ProviderError(f"Network error calling {url}: {exc}", retryable=True) from exc
        latency_ms = round((time.perf_counter() - start) * 1000.0, 1)

        try:
            parsed = json.loads(raw.decode("utf-8"))
            choice = parsed["choices"][0]
            content = choice["message"]["content"]
        except (UnicodeDecodeError, json.JSONDecodeError, KeyError, IndexError, TypeError) as exc:
            raise ProviderError(f"Malformed response from {url}: {exc}") from exc
        if not isinstance(content, str):
            raise ProviderError(f"Response from {url} has no string message content.")
        return Completion(
            content=content,
            model=str(parsed.get("model", payload["model"])),
            finish_reason=choice.get("finish_reason"),
            usage=dict(parsed.get("usage") or {}),
            latency_ms=latency_ms,
        )
