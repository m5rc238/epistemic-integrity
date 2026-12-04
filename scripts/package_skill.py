#!/usr/bin/env python3
"""Deterministically package epistemic-integrity/ into dist/*.zip and dist/*.skill."""

from __future__ import annotations

import sys
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from epistemic_eval.skill_loader import load_skill  # noqa: E402

SKILL_DIR = REPO_ROOT / "epistemic-integrity"
DIST_DIR = REPO_ROOT / "dist"
SKIP_NAMES = {".DS_Store", "__pycache__"}


def build_archive(output_path: Path) -> int:
    """Create a zip archive rooted at epistemic-integrity/."""
    count = 0
    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("epistemic-integrity/", b"")
        for path in sorted(SKILL_DIR.rglob("*")):
            if any(part in SKIP_NAMES for part in path.parts):
                continue
            rel = path.relative_to(REPO_ROOT)
            if path.is_dir():
                zf.writestr(f"{rel.as_posix()}/", b"")
            else:
                zf.write(path, arcname=rel.as_posix())
                count += 1
    return count


def main() -> int:
    skill = load_skill(SKILL_DIR / "SKILL.md")
    DIST_DIR.mkdir(parents=True, exist_ok=True)

    zip_path = DIST_DIR / "epistemic-integrity.zip"
    skill_path = DIST_DIR / "epistemic-integrity.skill"

    n_zip = build_archive(zip_path)
    n_skill = build_archive(skill_path)
    print(
        f"Packaged {skill.frontmatter['name']} v{skill.frontmatter.get('metadata.version', 'n/a')} "
        f"({n_zip} files) -> {zip_path.relative_to(REPO_ROOT)}, {skill_path.relative_to(REPO_ROOT)} ({n_skill} files)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
