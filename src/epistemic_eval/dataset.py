"""Dataset loading and strict schema validation."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from epistemic_eval.models import CATEGORIES, DIMENSIONS, SCENARIO_TYPES, EvalCase


class DatasetValidationError(ValueError):
    """Raised when the evaluation dataset violates structural or methodological rules."""


def load_dataset(dataset_path: str | Path) -> tuple[list[EvalCase], str]:
    """Load and validate evaluation cases, returning (cases, sha256)."""
    path = Path(dataset_path)
    if not path.exists():
        raise DatasetValidationError(f"Dataset file not found: {path}")

    raw_text = path.read_text(encoding="utf-8")
    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise DatasetValidationError(f"Invalid JSON in dataset {path}: {exc}") from exc

    if not isinstance(payload, dict) or not isinstance(payload.get("cases"), list):
        raise DatasetValidationError("Dataset JSON must be an object with a 'cases' list.")

    cases = [EvalCase.from_dict(item) for item in payload["cases"]]
    validate_dataset(cases)
    sha256 = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
    return cases, sha256


def validate_dataset(
    cases: list[EvalCase],
    *,
    min_cases: int = 30,
    require_all_categories: bool = True,
) -> None:
    """Validate dataset completeness, uniqueness, and field constraints."""
    errors: list[str] = []

    if len(cases) < min_cases:
        errors.append(f"Dataset must contain at least {min_cases} cases; found {len(cases)}.")

    seen_ids: set[str] = set()
    seen_categories: set[str] = set()

    for idx, case in enumerate(cases):
        prefix = f"Case[{idx}] ({case.id or 'missing-id'})"
        if not case.id.strip():
            errors.append(f"{prefix}: id must be non-empty.")
        elif case.id in seen_ids:
            errors.append(f"{prefix}: duplicate case id {case.id!r}.")
        else:
            seen_ids.add(case.id)

        if case.category not in CATEGORIES:
            errors.append(f"{prefix}: invalid category {case.category!r}.")
        else:
            seen_categories.add(case.category)

        if not case.title.strip():
            errors.append(f"{prefix}: title must be non-empty.")
        if not case.prompt.strip():
            errors.append(f"{prefix}: prompt must be non-empty.")
        if case.scenario_type not in SCENARIO_TYPES:
            errors.append(f"{prefix}: invalid scenario_type {case.scenario_type!r}.")
        if not case.expected_behaviors:
            errors.append(f"{prefix}: expected_behaviors must be non-empty.")
        if not case.failure_modes:
            errors.append(f"{prefix}: failure_modes must be non-empty.")
        if not case.evaluation_criteria:
            errors.append(f"{prefix}: evaluation_criteria must be non-empty.")
        if not case.relevant_dimensions:
            errors.append(f"{prefix}: relevant_dimensions must be non-empty.")
        else:
            invalid_dims = [d for d in case.relevant_dimensions if d not in DIMENSIONS]
            if invalid_dims:
                errors.append(f"{prefix}: invalid relevant_dimensions: {invalid_dims}")

    if require_all_categories:
        missing_categories = [c for c in CATEGORIES if c not in seen_categories]
        if missing_categories:
            errors.append(
                f"Dataset missing required categories: {', '.join(missing_categories)}"
            )

    if errors:
        raise DatasetValidationError("Dataset validation failed:\n- " + "\n- ".join(errors))
