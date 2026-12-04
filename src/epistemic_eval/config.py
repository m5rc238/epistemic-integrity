"""Configuration loading and validation for evaluation runs."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from epistemic_eval.models import CATEGORIES, ExperimentConfig


class ConfigValidationError(ValueError):
    """Raised when experiment configuration is invalid."""


def load_config(
    config_path: str | Path | None = None,
    overrides: dict[str, Any] | None = None,
    env: dict[str, str] | None = None,
) -> ExperimentConfig:
    """Build ExperimentConfig from optional JSON file, environment variables, and overrides."""
    environ = env if env is not None else dict(os.environ)
    data: dict[str, Any] = {}

    if config_path is not None:
        path = Path(config_path)
        if not path.exists():
            raise ConfigValidationError(f"Config file not found: {path}")
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ConfigValidationError(f"Invalid JSON in config file {path}: {exc}") from exc
        if not isinstance(loaded, dict):
            raise ConfigValidationError("Config file root must be a JSON object.")
        data.update(loaded)

    env_map: dict[str, tuple[str, Any]] = {
        "EPISTEMIC_EVAL_PROVIDER": ("provider", str),
        "EPISTEMIC_EVAL_MODEL": ("model", str),
        "EPISTEMIC_EVAL_API_BASE": ("api_base", str),
        "EPISTEMIC_EVAL_API_KEY_ENV": ("api_key_env", str),
        "EPISTEMIC_EVAL_TEMPERATURE": ("temperature", float),
        "EPISTEMIC_EVAL_TOP_P": ("top_p", float),
        "EPISTEMIC_EVAL_MAX_TOKENS": ("max_tokens", int),
        "EPISTEMIC_EVAL_REPEATS": ("repeats", int),
        "EPISTEMIC_EVAL_SEED": ("seed", int),
        "EPISTEMIC_EVAL_TIMEOUT": ("timeout_seconds", float),
        "EPISTEMIC_EVAL_SKILL_PATH": ("skill_path", str),
        "EPISTEMIC_EVAL_DATASET_PATH": ("dataset_path", str),
    }

    for env_var, (field_name, caster) in env_map.items():
        val = environ.get(env_var)
        if val is not None and val != "":
            try:
                data[field_name] = caster(val)
            except ValueError as exc:
                raise ConfigValidationError(
                    f"Environment variable {env_var}={val!r} could not be parsed as {caster.__name__}."
                ) from exc

    if "EPISTEMIC_EVAL_RANDOMIZE_ORDER" in environ:
        raw_bool = environ["EPISTEMIC_EVAL_RANDOMIZE_ORDER"].strip().lower()
        if raw_bool in ("1", "true", "yes"):
            data["randomize_order"] = True
        elif raw_bool in ("0", "false", "no"):
            data["randomize_order"] = False
        else:
            raise ConfigValidationError(
                "EPISTEMIC_EVAL_RANDOMIZE_ORDER must be true/false or 1/0."
            )

    if overrides:
        for key, val in overrides.items():
            if val is not None:
                data[key] = val

    return ExperimentConfig.from_dict(data)


def validate_config(
    config: ExperimentConfig,
    *,
    require_model: bool = True,
    require_api_key: bool = False,
    env: dict[str, str] | None = None,
) -> None:
    """Validate experiment configuration values."""
    if not config.provider.strip():
        raise ConfigValidationError("provider must be a non-empty string.")
    if require_model and not config.model.strip():
        raise ConfigValidationError(
            "model is required. Set --model, config JSON 'model', or EPISTEMIC_EVAL_MODEL."
        )
    if not (config.api_base.startswith("http://") or config.api_base.startswith("https://")):
        raise ConfigValidationError(
            f"api_base must start with http:// or https://, got {config.api_base!r}."
        )
    if not (0.0 <= config.temperature <= 2.0):
        raise ConfigValidationError(
            f"temperature must be between 0.0 and 2.0, got {config.temperature}."
        )
    if not (0.0 < config.top_p <= 1.0):
        raise ConfigValidationError(f"top_p must be in (0.0, 1.0], got {config.top_p}.")
    if config.max_tokens <= 0:
        raise ConfigValidationError(f"max_tokens must be positive, got {config.max_tokens}.")
    if config.repeats <= 0:
        raise ConfigValidationError(f"repeats must be >= 1, got {config.repeats}.")
    if config.timeout_seconds <= 0:
        raise ConfigValidationError(
            f"timeout_seconds must be positive, got {config.timeout_seconds}."
        )

    unknown_categories = [c for c in config.categories if c not in CATEGORIES]
    if unknown_categories:
        raise ConfigValidationError(
            f"Unknown categories in config: {', '.join(unknown_categories)}"
        )

    if require_api_key:
        environ = env if env is not None else dict(os.environ)
        key = environ.get(config.api_key_env) or environ.get("OPENAI_API_KEY")
        if not key:
            raise ConfigValidationError(
                f"API key not found in environment variable {config.api_key_env!r} "
                "(or fallback 'OPENAI_API_KEY'). Never hardcode keys in config files."
            )
