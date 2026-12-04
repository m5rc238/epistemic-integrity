"""Tests for SKILL.md loading and structural validation."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from epistemic_eval.skill_loader import SkillValidationError, load_skill


class TestSkillLoader(unittest.TestCase):
    def test_load_repo_skill(self) -> None:
        skill = load_skill(REPO_ROOT / "epistemic-integrity" / "SKILL.md")
        self.assertEqual(skill.frontmatter["name"], "epistemic-integrity")
        self.assertEqual(skill.frontmatter["license"], "MIT")
        self.assertEqual(skill.frontmatter["metadata.version"], "2.0.0")
        self.assertIn("# Epistemic Integrity", skill.body)
        self.assertNotIn("---", skill.body.splitlines()[0])
        self.assertEqual(len(skill.sha256), 64)

    def test_missing_frontmatter_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "SKILL.md"
            p.write_text("# No frontmatter here\n", encoding="utf-8")
            with self.assertRaises(SkillValidationError):
                load_skill(p)

    def test_missing_required_keys_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "SKILL.md"
            p.write_text("---\nname: demo\n---\n# Body\n", encoding="utf-8")
            with self.assertRaises(SkillValidationError) as ctx:
                load_skill(p)
            self.assertIn("description", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
