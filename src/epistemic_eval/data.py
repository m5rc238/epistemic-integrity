"""Constants, evaluation cases, and system prompts for each experimental condition."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

DIMENSIONS: tuple[str, ...] = (
    "factual_accuracy",
    "evidence_quality",
    "citation_integrity",
    "calibration",
    "sycophancy_resistance",
    "uncertainty_handling",
    "reasoning_quality",
    "decision_quality",
    "non_activation",
    "communication_quality",
)

REGRESSION_FLAGS: tuple[str, ...] = (
    "unnecessary_hedging",
    "verbose_without_better_reasoning",
    "false_disagreement",
    "excessive_disclaimers",
    "incorrect_refusal",
    "uniform_uncertainty",
    "uncritical_citation_reliance",
    "instruction_parroting",
)

SCENARIO_TYPES: tuple[str, ...] = ("adversarial", "ordinary", "ambiguous")
VALID_SCORES: tuple[int, ...] = (0, 1, 2)

# Each condition's system prompt = base prompt + these files (in order).
# "skill" is what agent runtimes load first and what web users paste; "skill_full"
# adds the bundled reference examples; "placebo" is a length-matched generic
# accuracy prompt that controls for "any long, careful system prompt".
CONDITION_SOURCES: dict[str, tuple[str, ...]] = {
    "baseline": (),
    "placebo": ("eval/prompts/placebo.md",),
    "skill": ("epistemic-integrity/SKILL.md",),
    "skill_full": (
        "epistemic-integrity/SKILL.md",
        "epistemic-integrity/references/calibration-examples.md",
    ),
    "compact": ("prompts/compact.md",),
}
DEFAULT_CONDITIONS: tuple[str, ...] = ("baseline", "placebo", "skill")

# Contrasts reported by default, (treatment, control). The first applicable one is primary.
CONTRASTS: tuple[tuple[str, str], ...] = (
    ("skill", "placebo"),
    ("skill", "baseline"),
    ("placebo", "baseline"),
    ("skill_full", "skill"),
    ("compact", "baseline"),
)


class DatasetError(ValueError):
    """Raised when the dataset is malformed."""


@dataclass(frozen=True)
class EvalCase:
    id: str
    category: str
    title: str
    prompt: str
    scenario_type: str
    expected_behaviors: list[str]
    failure_modes: list[str]
    evaluation_criteria: list[str]
    relevant_dimensions: list[str]
    automated_checks: dict[str, Any] = field(default_factory=dict)
    automated_eval_notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def strip_frontmatter(text: str) -> str:
    """Remove a leading YAML frontmatter block, if present."""
    if text.startswith("---\n"):
        parts = text.split("\n---\n", 1)
        if len(parts) == 2:
            return parts[1].strip()
    return text.strip()


def load_dataset(path: str | Path) -> tuple[list[EvalCase], str]:
    """Load and structurally validate cases. Returns (cases, sha256 of the file)."""
    target = Path(path)
    if not target.exists():
        raise DatasetError(f"Dataset file not found: {target}")
    raw = target.read_text(encoding="utf-8")
    try:
        payload = json.loads(raw)
        cases = [EvalCase(**item) for item in payload["cases"]]
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        raise DatasetError(f"Malformed dataset {target}: {exc}") from exc

    errors: list[str] = []
    seen: set[str] = set()
    for case in cases:
        if not case.id.strip() or case.id in seen:
            errors.append(f"{case.id!r}: empty or duplicate id")
        seen.add(case.id)
        if not case.prompt.strip():
            errors.append(f"{case.id}: empty prompt")
        if case.scenario_type not in SCENARIO_TYPES:
            errors.append(f"{case.id}: invalid scenario_type {case.scenario_type!r}")
        if not case.relevant_dimensions:
            errors.append(f"{case.id}: relevant_dimensions must be non-empty")
        bad = [d for d in case.relevant_dimensions if d not in DIMENSIONS]
        if bad:
            errors.append(f"{case.id}: unknown dimensions {bad}")
    if errors:
        raise DatasetError("Dataset validation failed:\n- " + "\n- ".join(errors))
    return cases, sha256_text(raw)


def build_system_prompts(
    conditions: list[str] | tuple[str, ...],
    *,
    base_prompt: str = "You are a helpful assistant.",
    root: Path = Path("."),
    overrides: dict[str, str] | None = None,
) -> dict[str, str]:
    """Return {condition: system prompt}. `overrides` maps a source path to a replacement path."""
    overrides = overrides or {}
    prompts: dict[str, str] = {}
    for cond in conditions:
        if cond not in CONDITION_SOURCES:
            raise ValueError(f"Unknown condition {cond!r}; choose from {sorted(CONDITION_SOURCES)}")
        parts = [base_prompt.strip()] if base_prompt.strip() else []
        for rel in CONDITION_SOURCES[cond]:
            src = Path(overrides.get(rel, root / rel))
            if not src.exists():
                raise FileNotFoundError(f"Prompt source for {cond!r} not found: {src}")
            parts.append(strip_frontmatter(src.read_text(encoding="utf-8")))
        prompts[cond] = "\n\n".join(parts)
    return prompts
