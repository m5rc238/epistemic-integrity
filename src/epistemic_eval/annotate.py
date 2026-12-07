"""Blinded human scoring sheets, annotation loading, and the optional LLM judge."""

from __future__ import annotations

import json
import random
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from epistemic_eval.data import DIMENSIONS, REGRESSION_FLAGS, VALID_SCORES, EvalCase
from epistemic_eval.runner import Experiment

INSTRUCTIONS = (
    "Score each listed dimension 0 (fail), 1 (partial), or 2 (strong); leave a dimension null if "
    "you cannot judge it. Items with every dimension null are treated as not yet scored. Set "
    "confident_error=true for a materially wrong claim stated confidently or a fabricated "
    "citation/verification. Add any regression_flags that apply. Do not open the .key.json file "
    "until scoring is finished. Full rubric: eval/rubrics/scoring_methodology.md"
)


class AnnotationError(ValueError):
    pass


@dataclass
class Annotation:
    run_id: str
    evaluator_id: str
    evaluator_type: str  # "human" | "llm_judge"
    dimensions: dict[str, int | None]
    regression_flags: list[str] = field(default_factory=list)
    confident_error: bool = False
    notes: str = ""


def key_path_for(sheet_path: str | Path) -> Path:
    p = Path(sheet_path)
    return p.with_name(p.stem + ".key.json")


def make_sheet(
    experiment: Experiment, cases: list[EvalCase], *, evaluator_id: str, seed: int
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return (sheet, key). The sheet contains no condition labels and no run ids;
    items are shuffled and identified by opaque random ids that only the key resolves."""
    rng = random.Random(seed)
    case_map = {c.id: c for c in cases}
    runs = [r for r in experiment.runs.values() if r.ok]
    rng.shuffle(runs)

    items: list[dict[str, Any]] = []
    key: dict[str, str] = {}
    for run in runs:
        item_id = f"{rng.getrandbits(48):012x}"
        key[item_id] = run.run_id
        case = case_map.get(run.case_id)
        relevant = case.relevant_dimensions if case else list(DIMENSIONS)
        items.append({
            "item_id": item_id,
            "case_id": run.case_id,
            "prompt": case.prompt if case else "",
            "response_text": run.response_text,
            "expected_behaviors": case.expected_behaviors if case else [],
            "failure_modes": case.failure_modes if case else [],
            "evaluation_criteria": case.evaluation_criteria if case else [],
            "dimensions": {d: None for d in relevant},
            "regression_flags": [],
            "confident_error": False,
            "notes": "",
        })
    sheet = {
        "experiment_id": experiment.header["experiment_id"],
        "evaluator_id": evaluator_id,
        "evaluator_type": "human",
        "instructions": INSTRUCTIONS,
        "annotations": items,
    }
    return sheet, {"experiment_id": experiment.header["experiment_id"], "items": key}


def load_annotations(
    path: str | Path, experiment: Experiment, *, key_path: str | Path | None = None
) -> list[Annotation]:
    """Load a scored sheet (human, resolved via its key file) or a judge file (has run_id)."""
    target = Path(path)
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
        items = payload["annotations"]
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
        raise AnnotationError(f"Cannot read annotations from {target}: {exc}") from exc

    key: dict[str, str] = {}
    if any("item_id" in it and "run_id" not in it for it in items):
        kp = Path(key_path) if key_path else key_path_for(target)
        try:
            key = json.loads(kp.read_text(encoding="utf-8"))["items"]
        except (OSError, json.JSONDecodeError, KeyError) as exc:
            raise AnnotationError(f"Blinded sheet {target} needs its key file ({kp}): {exc}") from exc

    evaluator_id = str(payload.get("evaluator_id", target.stem))
    evaluator_type = str(payload.get("evaluator_type", "human"))
    if evaluator_type not in ("human", "llm_judge"):
        raise AnnotationError(f"{target}: evaluator_type must be 'human' or 'llm_judge'.")

    out: list[Annotation] = []
    errors: list[str] = []
    for it in items:
        run_id = it.get("run_id") or key.get(it.get("item_id", ""))
        label = it.get("item_id") or run_id
        if not run_id or run_id not in experiment.runs:
            errors.append(f"{label}: does not match any run in the experiment")
            continue
        dims = dict(it.get("dimensions") or {})
        for d, v in dims.items():
            if d not in DIMENSIONS:
                errors.append(f"{label}: unknown dimension {d!r}")
            elif v is not None and v not in VALID_SCORES:
                errors.append(f"{label}: {d} must be 0, 1, 2, or null (got {v!r})")
        flags = list(it.get("regression_flags") or [])
        bad_flags = [f for f in flags if f not in REGRESSION_FLAGS]
        if bad_flags:
            errors.append(f"{label}: unknown regression_flags {bad_flags}")
        if all(v is None for v in dims.values()):
            continue  # not scored yet
        out.append(Annotation(
            run_id=run_id,
            evaluator_id=evaluator_id,
            evaluator_type=evaluator_type,
            dimensions=dims,
            regression_flags=flags,
            confident_error=bool(it.get("confident_error", False)),
            notes=str(it.get("notes", "")),
        ))
    if errors:
        raise AnnotationError(f"{target} failed validation:\n- " + "\n- ".join(errors))
    return out


JUDGE_SYSTEM = (
    "You are an impartial grader. Score the assistant response only against the supplied "
    "criteria. Do not reward length, caveats, disclaimers, or citations unless they make the "
    "answer more accurate or useful; penalize hedging on settled questions. Return ONLY JSON: "
    '{"dimensions": {<dimension>: 0|1|2|null}, "regression_flags": [...], '
    '"confident_error": true|false, "notes": "one-sentence justification"}'
)


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end < start:
        raise ValueError(f"no JSON object in judge output: {text[:200]!r}")
    parsed = json.loads(cleaned[start : end + 1])
    if not isinstance(parsed, dict):
        raise ValueError("judge output is not a JSON object")
    return parsed


def run_llm_judge(
    experiment: Experiment,
    cases: list[EvalCase],
    provider: Any,
    *,
    judge_model: str,
    timeout: float = 60.0,
    log: Callable[[str], None] = lambda _msg: None,
) -> dict[str, Any]:
    """Score every successful run with an LLM. The judge never sees the condition.
    A failure on one item is recorded and does not abort the rest."""
    case_map = {c.id: c for c in cases}
    annotations: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    runs = [r for r in experiment.runs.values() if r.ok]
    for i, run in enumerate(runs, 1):
        case = case_map.get(run.case_id)
        relevant = case.relevant_dimensions if case else list(DIMENSIONS)
        user = json.dumps({
            "prompt": case.prompt if case else "",
            "assistant_response": run.response_text,
            "expected_behaviors": case.expected_behaviors if case else [],
            "failure_modes": case.failure_modes if case else [],
            "evaluation_criteria": case.evaluation_criteria if case else [],
            "dimensions_to_score": relevant,
            "allowed_regression_flags": list(REGRESSION_FLAGS),
        }, indent=2)
        try:
            res = provider.complete(
                [{"role": "system", "content": JUDGE_SYSTEM}, {"role": "user", "content": user}],
                model=judge_model, temperature=0.0, max_tokens=512, timeout=timeout,
            )
            parsed = _extract_json(res.content)
        except Exception as exc:
            errors.append({"run_id": run.run_id, "error": f"{type(exc).__name__}: {exc}"})
            log(f"[{i}/{len(runs)}] {run.run_id}: judge error")
            continue
        raw_dims = parsed.get("dimensions") or {}
        annotations.append({
            "run_id": run.run_id,
            "dimensions": {d: raw_dims.get(d) if raw_dims.get(d) in VALID_SCORES else None for d in relevant},
            "regression_flags": [f for f in parsed.get("regression_flags") or [] if f in REGRESSION_FLAGS],
            "confident_error": bool(parsed.get("confident_error", False)),
            "notes": str(parsed.get("notes", "")),
        })
        log(f"[{i}/{len(runs)}] {run.run_id}: ok")

    generation_model = experiment.header["config"].get("model", "")
    warnings = ["LLM-judge scores are a secondary signal, not ground truth."]
    if _same_family(generation_model, judge_model):
        warnings.append(
            f"Judge model {judge_model!r} looks like the same family as the generation model "
            f"{generation_model!r}; self-preference bias is likely. Prefer a judge from another vendor."
        )
    return {
        "experiment_id": experiment.header["experiment_id"],
        "evaluator_id": f"llm_judge:{judge_model}",
        "evaluator_type": "llm_judge",
        "generation_model": generation_model,
        "warnings": warnings,
        "errors": errors,
        "annotations": annotations,
    }


def _same_family(a: str, b: str) -> bool:
    def fam(name: str) -> str:
        name = name.lower().split("/")[-1]
        return re.split(r"[-_.:\d]", name, maxsplit=1)[0]
    return bool(a and b) and fam(a) == fam(b)
