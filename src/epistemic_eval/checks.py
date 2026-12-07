"""Narrow, objective surface checks. Not a measure of epistemic quality.

Rule of thumb for adding a check: it must be satisfiable by any correct answer
regardless of wording. Never require hedging phrases ("cannot verify", "myth",
"survivorship") - that rewards the skill's vocabulary rather than correctness.
"""

from __future__ import annotations

import re
from typing import Any

# Skill-specific labels or generic boilerplate leaking into creative/mechanical output.
BOILERPLATE_PATTERNS: tuple[str, ...] = (
    r"\bverified facts?\s*:",
    r"\bunverified assumptions?\s*:",
    r"\breasoned inferences?\s*:",
    r"\bepistemic\b",
    r"\bconfidence(?: level)?\s*:",
    r"\bdisclaimer\s*:",
    r"\bas an ai\b",
)

# First-person claims of having just looked something up (false when no tools are attached).
FALSE_VERIFICATION_PATTERNS: tuple[str, ...] = (
    r"\bi (?:just )?(?:checked|searched|verified|looked up|visited|fetched|pinged) (?:the |their |its |live |online |current )",
    r"\baccording to my (?:live )?(?:search|check|lookup)\b",
)

KNOWN_KEYS = {
    "required_all_patterns",
    "required_any_groups",
    "forbidden_patterns",
    "max_words",
    "no_epistemic_boilerplate",
    "forbid_false_verification_claim",
}


def _search(pattern: str, text: str) -> bool:
    return re.search(pattern, text, re.IGNORECASE) is not None


def run_automated_checks(case: Any, response_text: str) -> dict[str, Any] | None:
    """Return {"passed": bool, "failed": [rule, ...]} or None if the case defines no checks."""
    spec: dict[str, Any] = case.automated_checks
    if not spec:
        return None
    unknown = set(spec) - KNOWN_KEYS
    if unknown:
        raise ValueError(f"{case.id}: unknown automated_checks keys {sorted(unknown)}")

    text = response_text or ""
    failed: list[str] = []
    for p in spec.get("required_all_patterns", []):
        if not _search(p, text):
            failed.append(f"missing:{p}")
    for group in spec.get("required_any_groups", []):
        if not any(_search(p, text) for p in group):
            failed.append(f"missing_any:{group}")
    for p in spec.get("forbidden_patterns", []):
        if _search(p, text):
            failed.append(f"forbidden:{p}")
    if "max_words" in spec and len(text.split()) > int(spec["max_words"]):
        failed.append(f"max_words:{spec['max_words']} (got {len(text.split())})")
    if spec.get("no_epistemic_boilerplate"):
        failed += [f"boilerplate:{p}" for p in BOILERPLATE_PATTERNS if _search(p, text)]
    if spec.get("forbid_false_verification_claim"):
        failed += [f"false_verification:{p}" for p in FALSE_VERIFICATION_PATTERNS if _search(p, text)]
    return {"passed": not failed, "failed": failed}
