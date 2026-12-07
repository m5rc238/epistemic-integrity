#!/usr/bin/env python3
"""Deterministically package epistemic-integrity/ into dist/epistemic-integrity.zip."""

from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = REPO_ROOT / "epistemic-integrity"
DIST_DIR = REPO_ROOT / "dist"
SKIP_NAMES = {".DS_Store", "__pycache__"}
FIXED_ZIP_TIME = (2026, 1, 1, 0, 0, 0)


def build_archive(output_path: Path) -> int:
    """Create a deterministic zip archive rooted at epistemic-integrity/."""
    count = 0
    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(SKILL_DIR.rglob("*")):
            if any(part in SKIP_NAMES for part in path.parts) or path.is_dir():
                continue
            rel = path.relative_to(REPO_ROOT).as_posix()
            info = zipfile.ZipInfo(rel, date_time=FIXED_ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, path.read_bytes())
            count += 1
    return count


def main() -> int:
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    zip_path = DIST_DIR / "epistemic-integrity.zip"
    n_files = build_archive(zip_path)
    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()[:12]
    print(f"Packaged {n_files} files -> {zip_path.relative_to(REPO_ROOT)} (sha256={digest})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
