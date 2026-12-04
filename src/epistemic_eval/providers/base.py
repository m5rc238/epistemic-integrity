"""Abstract provider interface for LLM evaluation backends."""

from __future__ import annotations

from abc import ABC, abstractmethod

from epistemic_eval.models import CompletionResult


class ProviderError(RuntimeError):
    """Raised when an LLM provider call fails."""


class BaseProvider(ABC):
    """Base interface implemented by all model providers."""

    @abstractmethod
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
        """Execute a single chat completion request."""
