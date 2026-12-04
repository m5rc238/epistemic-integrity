"""Tests for experiment configuration loading and validation."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from epistemic_eval.config import ConfigValidationError, load_config, validate_config
from epistemic_eval.models import ExperimentConfig


class TestConfig(unittest.TestCase):
    def test_env_and_override_precedence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_file = Path(tmp) / "cfg.json"
            cfg_file.write_text(
                json.dumps({"model": "file-model", "temperature": 0.5, "repeats": 2}),
                encoding="utf-8",
            )
            env = {
                "EPISTEMIC_EVAL_MODEL": "env-model",
                "EPISTEMIC_EVAL_REPEATS": "3",
                "EPISTEMIC_EVAL_RANDOMIZE_ORDER": "false",
            }
            cfg = load_config(
                config_path=cfg_file,
                overrides={"model": "cli-model"},
                env=env,
            )
            self.assertEqual(cfg.model, "cli-model")
            self.assertEqual(cfg.temperature, 0.5)
            self.assertEqual(cfg.repeats, 3)
            self.assertFalse(cfg.randomize_order)

    def test_invalid_values_raise_config_error(self) -> None:
        with self.assertRaises(ConfigValidationError):
            validate_config(ExperimentConfig(model=""), require_model=True)

        with self.assertRaises(ConfigValidationError):
            validate_config(ExperimentConfig(model="m", temperature=3.0))

        with self.assertRaises(ConfigValidationError):
            validate_config(ExperimentConfig(model="m", api_base="ftp://bad"))

        with self.assertRaises(ConfigValidationError):
            validate_config(ExperimentConfig(model="m", repeats=0))

        with self.assertRaises(ConfigValidationError):
            validate_config(ExperimentConfig(model="m", categories=["nonexistent_cat"]))

    def test_require_api_key_checks_env(self) -> None:
        cfg = ExperimentConfig(model="test-model", api_key_env="CUSTOM_KEY_ENV")
        with self.assertRaises(ConfigValidationError):
            validate_config(cfg, require_api_key=True, env={})
        # Succeeds when key present
        validate_config(cfg, require_api_key=True, env={"CUSTOM_KEY_ENV": "sk-test"})


if __name__ == "__main__":
    unittest.main()
