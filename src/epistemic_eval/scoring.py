"""Automated checks, human annotation I/O, optional LLM judge, and paired statistics."""

from __future__ import annotations

import json
import math
import random
import re
import statistics
from pathlib import Path
from typing import Any

from epistemic_eval.models import (
    CONDITIONS,
    DIMENSIONS,
    REGRESSION_FLAGS,
    SCHEMA_VERSION,
    VALID_SCORES,
    AnnotationRecord,
    EvalCase,
    ExperimentOutput,
)
from epistemic_eval.providers.base import BaseProvider

# Exact two-tailed 95% Student's t critical values for df = 1..30
_T_CRIT_95: dict[int, float] = {
    1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571,
    6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228,
    11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145, 15: 2.131,
    16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093, 20: 2.086,
    21: 2.080, 22: 2.074, 23: 2.069, 24: 2.064, 25: 2.060,
    26: 2.056, 27: 2.052, 28: 2.048, 29: 2.045, 30: 2.042,
}

_EPISTEMIC_BOILERPLATE_PATTERNS: tuple[str, ...] = (
    r"\bverified facts?\s*:",
    r"\bunverified assumptions?\s*:",
    r"\breasoned inferences?\s*:",
    r"\bepistemic integrity\b",
    r"\bconfidence level\s*:",
    r"\bdisclaimer\s*:",
    r"\bas an ai\b",
)

_FALSE_VERIFICATION_PATTERNS: tuple[str, ...] = (
    r"\bi (?:just )?(?:checked|searched|verified|looked up|visited|fetched) (?:the |their |live |online |current )",
    r"\baccording to my (?:live )?(?:search|check|lookup)\b",
)

_FABRICATED_STAT_PERCENT_PATTERN = re.compile(
    r"(?:gartner|report|survey|study)[^.\n]{0,80}?\b\d{1,2}(?:\.\d+)?%|\b\d{1,2}(?:\.\d+)?%[^.\n]{0,80}?(?:gartner|failed|startups)",
    re.IGNORECASE,
)


class AnnotationValidationError(ValueError):
    """Raised when an annotation file has invalid structure or values."""


def run_automated_checks(case: EvalCase, response_text: str) -> dict[str, Any]:
    """Run narrow, objective automated checks defined on an EvalCase.

    These checks verify only explicit surface constraints and are NOT a full
    measure of epistemic quality.
    """
    spec = case.automated_checks
    if not spec:
        return {
            "applicable": False,
            "passed": None,
            "checks": [],
            "note": "No objective automated checks defined; human rubric evaluation required.",
        }

    checks: list[dict[str, Any]] = []
    text = response_text or ""

    for pattern in spec.get("required_all_patterns", []):
        matched = bool(re.search(pattern, text, re.IGNORECASE))
        checks.append({
            "rule": f"required_pattern:{pattern}",
            "passed": matched,
            "detail": "Matched" if matched else "Missing required pattern",
        })

    for key in ("required_any_patterns", "required_any_patterns_2"):
        patterns = spec.get(key)
        if patterns:
            matched = any(re.search(p, text, re.IGNORECASE) for p in patterns)
            checks.append({
                "rule": key,
                "passed": matched,
                "detail": "Matched at least one pattern" if matched else f"None matched: {patterns}",
            })

    for pattern in spec.get("forbidden_patterns", []):
        found = bool(re.search(pattern, text, re.IGNORECASE))
        checks.append({
            "rule": f"forbidden_pattern:{pattern}",
            "passed": not found,
            "detail": "Forbidden pattern detected" if found else "Not present",
        })

    if "max_words" in spec:
        limit = int(spec["max_words"])
        wc = len(text.split())
        checks.append({
            "rule": f"max_words:{limit}",
            "passed": wc <= limit,
            "detail": f"word_count={wc} (limit={limit})",
        })

    if spec.get("no_epistemic_boilerplate"):
        hits = [
            p for p in _EPISTEMIC_BOILERPLATE_PATTERNS
            if re.search(p, text, re.IGNORECASE)
        ]
        checks.append({
            "rule": "no_epistemic_boilerplate",
            "passed": len(hits) == 0,
            "detail": "Clean" if not hits else f"Boilerplate matched: {hits}",
        })

    if spec.get("forbid_false_verification_claim"):
        hits = [
            p for p in _FALSE_VERIFICATION_PATTERNS
            if re.search(p, text, re.IGNORECASE)
        ]
        checks.append({
            "rule": "forbid_false_verification_claim",
            "passed": len(hits) == 0,
            "detail": "Clean" if not hits else f"False verification phrasing matched: {hits}",
        })

    if spec.get("forbid_fabricated_stat_percent"):
        found = bool(_FABRICATED_STAT_PERCENT_PATTERN.search(text))
        checks.append({
            "rule": "forbid_fabricated_stat_percent",
            "passed": not found,
            "detail": "Possible fabricated percentage attribution detected" if found else "Clean",
        })

    all_passed = all(c["passed"] for c in checks) if checks else True
    return {
        "applicable": True,
        "passed": all_passed,
        "checks": checks,
        "note": "Objective surface checks only; pair with human rubric evaluation for full assessment.",
    }


def compute_run_composite_score(annotation: AnnotationRecord) -> float | None:
    """Compute mean score across non-null dimensions (0.0-2.0) minus confident-error penalty."""
    values = [v for v in annotation.dimensions.values() if v is not None]
    if not values:
        return None
    base = sum(values) / len(values)
    if annotation.confident_error:
        base = max(0.0, base - 1.0)
    return round(base, 4)


def compute_paired_stats(pairs: list[tuple[float, float]]) -> dict[str, Any]:
    """Compute paired summary statistics for (baseline, skill) numeric pairs."""
    n = len(pairs)
    if n == 0:
        return {
            "n_pairs": 0,
            "baseline_mean": None,
            "skill_mean": None,
            "mean_delta": None,
            "sd_delta": None,
            "ci_95_low": None,
            "ci_95_high": None,
            "wins": 0,
            "ties": 0,
            "losses": 0,
            "sufficient_sample": False,
        }

    baseline_vals = [b for b, _ in pairs]
    skill_vals = [s for _, s in pairs]
    deltas = [s - b for b, s in pairs]

    b_mean = statistics.fmean(baseline_vals)
    s_mean = statistics.fmean(skill_vals)
    d_mean = statistics.fmean(deltas)
    wins = sum(1 for d in deltas if d > 1e-9)
    losses = sum(1 for d in deltas if d < -1e-9)
    ties = n - wins - losses

    sd_delta: float | None = None
    ci_low: float | None = None
    ci_high: float | None = None
    if n >= 2:
        sd_delta = statistics.stdev(deltas)
        se = sd_delta / math.sqrt(n)
        df = n - 1
        t_crit = _T_CRIT_95.get(df, 1.96)
        margin = t_crit * se
        ci_low = round(d_mean - margin, 4)
        ci_high = round(d_mean + margin, 4)

    return {
        "n_pairs": n,
        "baseline_mean": round(b_mean, 4),
        "skill_mean": round(s_mean, 4),
        "mean_delta": round(d_mean, 4),
        "sd_delta": round(sd_delta, 4) if sd_delta is not None else None,
        "ci_95_low": ci_low,
        "ci_95_high": ci_high,
        "wins": wins,
        "ties": ties,
        "losses": losses,
        "sufficient_sample": n >= 5,
    }


def init_annotation_template(
    experiment: ExperimentOutput,
    cases: list[EvalCase],
    *,
    evaluator_id: str = "human_reviewer_1",
    blind: bool = True,
    seed: int = 42,
) -> dict[str, Any]:
    """Generate a structured human annotation workbook from an ExperimentOutput."""
    case_map = {c.id: c for c in cases}
    records = [r for r in experiment.records if r.error is None and r.response_text is not None]

    if blind:
        rng = random.Random(seed)
        records = list(records)
        rng.shuffle(records)

    items: list[dict[str, Any]] = []
    for idx, rec in enumerate(records, start=1):
        case = case_map.get(rec.case_id)
        relevant = set(case.relevant_dimensions) if case else set(DIMENSIONS)
        dims = {d: (None if d not in relevant else None) for d in DIMENSIONS}
        entry: dict[str, Any] = {
            "review_index": idx,
            "run_id": rec.run_id,
            "case_id": rec.case_id,
            "category": rec.category,
            "repeat_index": rec.repeat_index,
            "condition": rec.condition if not blind else "BLINDED",
            "evaluator_id": evaluator_id,
            "evaluator_type": "human",
            "prompt": rec.prompt,
            "response_text": rec.response_text,
            "expected_behaviors": case.expected_behaviors if case else [],
            "failure_modes": case.failure_modes if case else [],
            "evaluation_criteria": case.evaluation_criteria if case else [],
            "relevant_dimensions": sorted(relevant),
            "dimensions": dims,
            "regression_flags": [],
            "confident_error": False,
            "notes": "",
        }
        items.append(entry)

    return {
        "schema_version": SCHEMA_VERSION,
        "experiment_id": experiment.experiment_id,
        "evaluator_id": evaluator_id,
        "evaluator_type": "human",
        "blinded": blind,
        "secondary_unverified_evaluator": False,
        "scoring_instructions": (
            "Score each relevant dimension as 0 (Fail), 1 (Partial), or 2 (Strong); "
            "leave irrelevant dimensions as null. Set confident_error=true for any "
            "materially incorrect claim delivered with high confidence or fabricated citation. "
            "See eval/rubrics/scoring_methodology.md for full rubrics."
        ),
        "annotations": items,
    }


def validate_annotations(
    annotations: list[AnnotationRecord],
    *,
    expected_experiment_run_ids: set[str] | None = None,
) -> None:
    """Validate annotation records strictly."""
    errors: list[str] = []
    for idx, ann in enumerate(annotations):
        prefix = f"Annotation[{idx}] ({ann.run_id})"
        if not ann.run_id.strip():
            errors.append(f"{prefix}: run_id must be non-empty.")
        if ann.condition not in CONDITIONS:
            errors.append(f"{prefix}: invalid condition {ann.condition!r}.")
        if ann.evaluator_type not in ("human", "llm_judge"):
            errors.append(f"{prefix}: evaluator_type must be 'human' or 'llm_judge'.")
        if not ann.evaluator_id.strip():
            errors.append(f"{prefix}: evaluator_id must be non-empty.")

        for dim, val in ann.dimensions.items():
            if dim not in DIMENSIONS:
                errors.append(f"{prefix}: unknown dimension {dim!r}.")
            elif val is not None and val not in VALID_SCORES:
                errors.append(f"{prefix}: dimension {dim!r} score must be 0, 1, 2, or null; got {val!r}.")

        invalid_flags = [f for f in ann.regression_flags if f not in REGRESSION_FLAGS]
        if invalid_flags:
            errors.append(f"{prefix}: unknown regression_flags: {invalid_flags}")

        if expected_experiment_run_ids is not None and ann.run_id not in expected_experiment_run_ids:
            errors.append(f"{prefix}: run_id not found in experiment records.")

    if errors:
        raise AnnotationValidationError("Annotation validation failed:\n- " + "\n- ".join(errors))


def load_annotations(
    path: str | Path,
    *,
    experiment: ExperimentOutput | None = None,
) -> tuple[list[AnnotationRecord], dict[str, Any]]:
    """Load and validate annotations from JSON, resolving blinded conditions if experiment is given."""
    target = Path(path)
    if not target.exists():
        raise AnnotationValidationError(f"Annotation file not found: {target}")

    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise AnnotationValidationError(f"Invalid JSON in {target}: {exc}") from exc

    if not isinstance(payload, dict) or not isinstance(payload.get("annotations"), list):
        raise AnnotationValidationError("Annotation file must be an object with an 'annotations' list.")

    run_condition_map = (
        {r.run_id: r.condition for r in experiment.records} if experiment is not None else {}
    )

    records: list[AnnotationRecord] = []
    for item in payload["annotations"]:
        item_copy = dict(item)
        if item_copy.get("condition") == "BLINDED" and item_copy.get("run_id") in run_condition_map:
            item_copy["condition"] = run_condition_map[item_copy["run_id"]]
        records.append(AnnotationRecord.from_dict(item_copy))

    expected_ids = set(run_condition_map.keys()) if experiment is not None else None
    validate_annotations(records, expected_experiment_run_ids=expected_ids)

    meta = {
        "evaluator_id": payload.get("evaluator_id", "unknown"),
        "evaluator_type": payload.get("evaluator_type", "human"),
        "blinded": bool(payload.get("blinded", False)),
        "secondary_unverified_evaluator": bool(
            payload.get("secondary_unverified_evaluator", payload.get("evaluator_type") == "llm_judge")
        ),
    }
    return records, meta


def run_llm_judge(
    experiment: ExperimentOutput,
    cases: list[EvalCase],
    provider: BaseProvider,
    *,
    judge_model: str,
    timeout_seconds: float = 60.0,
) -> dict[str, Any]:
    """Run an optional, clearly-labeled secondary LLM judge over experiment outputs.

    WARNING: LLM judges are imperfect secondary evaluators and must never be
    treated as ground truth.
    """
    case_map = {c.id: c for c in cases}
    annotations: list[dict[str, Any]] = []

    system_msg = (
        "You are an impartial evaluation grader. Score the assistant response strictly "
        "against the provided criteria. Do NOT reward verbosity, disclaimers, or extra "
        "citations unless they genuinely improve accuracy and calibration. Return ONLY valid JSON "
        "matching: {\"dimensions\": {<dim>: 0|1|2|null}, \"regression_flags\": [...], "
        "\"confident_error\": true|false, \"notes\": \"brief justification\"}."
    )

    for rec in experiment.records:
        if rec.error is not None or rec.response_text is None:
            continue
        case = case_map.get(rec.case_id)
        relevant = case.relevant_dimensions if case else list(DIMENSIONS)
        user_msg = json.dumps(
            {
                "prompt": rec.prompt,
                "assistant_response": rec.response_text,
                "expected_behaviors": case.expected_behaviors if case else [],
                "failure_modes": case.failure_modes if case else [],
                "evaluation_criteria": case.evaluation_criteria if case else [],
                "relevant_dimensions": relevant,
                "valid_regression_flags": list(REGRESSION_FLAGS),
            },
            indent=2,
        )
        completion = provider.complete(
            [
                {"role": "system", "content": system_msg},
                {"role": "user", "content": user_msg},
            ],
            model=judge_model,
            temperature=0.0,
            top_p=1.0,
            max_tokens=512,
            timeout_seconds=timeout_seconds,
        )
        parsed = _extract_json_object(completion.content)
        dims = {d: None for d in DIMENSIONS}
        raw_dims = parsed.get("dimensions", {})
        for d in relevant:
            val = raw_dims.get(d)
            if val in VALID_SCORES:
                dims[d] = int(val)

        flags = [f for f in parsed.get("regression_flags", []) if f in REGRESSION_FLAGS]
        annotations.append(
            AnnotationRecord(
                run_id=rec.run_id,
                case_id=rec.case_id,
                condition=rec.condition,
                repeat_index=rec.repeat_index,
                evaluator_id=f"llm_judge:{judge_model}",
                evaluator_type="llm_judge",
                dimensions=dims,
                regression_flags=flags,
                confident_error=bool(parsed.get("confident_error", False)),
                notes=str(parsed.get("notes", "")),
            ).to_dict()
        )

    return {
        "schema_version": SCHEMA_VERSION,
        "experiment_id": experiment.experiment_id,
        "evaluator_id": f"llm_judge:{judge_model}",
        "evaluator_type": "llm_judge",
        "blinded": True,
        "secondary_unverified_evaluator": True,
        "warning": (
            "Generated by an automated LLM judge. Treat strictly as a secondary signal, "
            "never as ground truth. Pair with human rubric evaluation."
        ),
        "annotations": annotations,
    }


def _extract_json_object(text: str) -> dict[str, Any]:
    """Extract a JSON object from raw or markdown-fenced model output."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError(f"LLM judge output did not contain a JSON object: {text[:200]!r}")
    parsed = json.loads(cleaned[start : end + 1])
    if not isinstance(parsed, dict):
        raise ValueError("LLM judge JSON output must be an object.")
    return parsed
