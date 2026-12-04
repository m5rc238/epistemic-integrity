"""Loader and validator for Agent Skills (agentskills.io/v1) SKILL.md files."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path


class SkillValidationError(ValueError):
    """Raised when SKILL.md does not meet structural requirements."""


@dataclass(frozen=True)
class LoadedSkill:
    """Parsed SKILL.md content with frontmatter metadata and body text."""

    path: Path
    frontmatter: dict[str, str]
    body: str
    sha256: str


REQUIRED_FRONTMATTER_KEYS: tuple[str, ...] = (
    "name",
    "description",
    "license",
    "compatibility",
)


def _parse_simple_yaml_frontmatter(raw: str) -> dict[str, str]:
    """Parse flat and folded YAML frontmatter without external dependencies."""
    result: dict[str, str] = {}
    lines = raw.splitlines()
    current_key: str | None = None
    multiline_parts: list[str] = []

    def flush() -> None:
        nonlocal current_key, multiline_parts
        if current_key is not None and multiline_parts:
            result[current_key] = " ".join(p.strip() for p in multiline_parts if p.strip())
        current_key = None
        multiline_parts = []

    for line in lines:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line.startswith("  ") or line.startswith("\t"):
            stripped = line.strip()
            if current_key == "metadata" and ":" in stripped:
                sub_k, sub_v = stripped.split(":", 1)
                result[f"metadata.{sub_k.strip()}"] = sub_v.strip().strip('"').strip("'")
            elif current_key is not None:
                multiline_parts.append(stripped)
            continue
        flush()
        if ":" not in line:
            raise SkillValidationError(f"Malformed frontmatter line: {line!r}")
        key, value = line.split(":", 1)
        key = key.strip()
        value = value.strip()
        if value in (">", ">-", "|", "|-", ""):
            current_key = key
            multiline_parts = []
        else:
            result[key] = value.strip('"').strip("'")
    flush()
    return result


def load_skill(skill_path: str | Path) -> LoadedSkill:
    """Load, parse, and validate SKILL.md."""
    path = Path(skill_path)
    if not path.exists():
        raise SkillValidationError(f"Skill file not found: {path}")

    raw_text = path.read_text(encoding="utf-8")
    if not raw_text.startswith("---\n"):
        raise SkillValidationError("SKILL.md must begin with YAML frontmatter ('---').")

    parts = raw_text.split("\n---\n", 1)
    if len(parts) != 2:
        raise SkillValidationError("SKILL.md is missing closing YAML frontmatter delimiter ('---').")

    frontmatter_raw = parts[0][4:]
    body = parts[1].strip()
    if not body:
        raise SkillValidationError("SKILL.md body is empty.")

    frontmatter = _parse_simple_yaml_frontmatter(frontmatter_raw)
    missing = [k for k in REQUIRED_FRONTMATTER_KEYS if not frontmatter.get(k)]
    if missing:
        raise SkillValidationError(
            f"SKILL.md frontmatter missing required keys: {', '.join(missing)}"
        )

    sha256 = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
    return LoadedSkill(path=path, frontmatter=frontmatter, body=body, sha256=sha256)
