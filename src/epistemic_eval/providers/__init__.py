"""Provider registry for extensible LLM backends."""

from __future__ import annotations

from typing import Callable

from epistemic_eval.models import ExperimentConfig
from epistemic_eval.providers.base import BaseProvider, ProviderError
from epistemic_eval.providers.openai_compat import OpenAICompatibleProvider

ProviderFactory = Callable[[ExperimentConfig], BaseProvider]

_REGISTRY: dict[str, ProviderFactory] = {
    "openai_compatible": lambda cfg: OpenAICompatibleProvider(
        api_base=cfg.api_base,
        api_key_env=cfg.api_key_env,
    ),
}


def register_provider(name: str, factory: ProviderFactory) -> None:
    """Register a custom provider factory by name."""
    if not name.strip():
        raise ValueError("Provider name must be non-empty.")
    _REGISTRY[name] = factory


def list_providers() -> list[str]:
    """Return registered provider names."""
    return sorted(_REGISTRY.keys())


def create_provider(config: ExperimentConfig) -> BaseProvider:
    """Instantiate a provider from experiment configuration."""
    factory = _REGISTRY.get(config.provider)
    if factory is None:
        supported = ", ".join(list_providers())
        raise ProviderError(
            f"Unknown provider {config.provider!r}. Registered providers: {supported}"
        )
    return factory(config)


__all__ = [
    "BaseProvider",
    "OpenAICompatibleProvider",
    "ProviderError",
    "create_provider",
    "list_providers",
    "register_provider",
]
