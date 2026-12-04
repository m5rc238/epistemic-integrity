"""Experiment execution engine for Condition A (baseline) vs Condition B (skill)."""

from __future__ import annotations

import hashlib
import json
import random
import uuid
from datetime import datetime, timezone
from pathlib import Path

from epistemic_eval.config import validate_config
from epistemic_eval.dataset import load_dataset
from epistemic_eval.models import (
    SCHEMA_VERSION,
    EvalCase,
    ExperimentConfig,
    ExperimentOutput,
    RunRecord,
)
from epistemic_eval.providers import BaseProvider, create_provider
from epistemic_eval.scoring import run_automated_checks
from epistemic_eval.skill_loader import load_skill


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def select_cases(
    cases: list[EvalCase],
    *,
    categories: list[str] | None = None,
    case_ids: list[str] | None = None,
) -> list[EvalCase]:
    """Filter cases by optional category or explicit case IDs."""
    selected = cases
    if categories:
        cat_set = set(categories)
        selected = [c for c in selected if c.category in cat_set]
    if case_ids:
        id_set = set(case_ids)
        selected = [c for c in selected if c.id in id_set]
    return selected


def build_execution_schedule(
    cases: list[EvalCase],
    *,
    repeats: int,
    randomize_order: bool,
    seed: int,
) -> list[tuple[EvalCase, int, str]]:
    """Create paired (case, repeat_index, condition) schedule."""
    tasks: list[tuple[EvalCase, int, str]] = []
    for repeat_idx in range(repeats):
        for case in cases:
            tasks.append((case, repeat_idx, "baseline"))
            tasks.append((case, repeat_idx, "skill"))
    if randomize_order:
        rng = random.Random(seed)
        rng.shuffle(tasks)
    return tasks


def run_experiment(
    config: ExperimentConfig,
    *,
    provider: BaseProvider | None = None,
    output_path: str | Path | None = None,
) -> ExperimentOutput:
    """Execute a paired baseline-vs-skill evaluation experiment."""
    validate_config(config, require_model=True, require_api_key=(provider is None))

    loaded_skill = load_skill(config.skill_path)
    all_cases, dataset_sha256 = load_dataset(config.dataset_path)
    cases = select_cases(
        all_cases,
        categories=config.categories or None,
        case_ids=config.case_ids or None,
    )
    if not cases:
        raise ValueError("No evaluation cases matched the configured filters.")

    active_provider = provider if provider is not None else create_provider(config)

    baseline_system = config.baseline_system_prompt
    skill_system = (
        f"{config.baseline_system_prompt}\n\n{loaded_skill.body}"
        if config.baseline_system_prompt.strip()
        else loaded_skill.body
    )
    system_prompts = {
        "baseline": (baseline_system, _sha256_text(baseline_system)),
        "skill": (skill_system, _sha256_text(skill_system)),
    }

    schedule = build_execution_schedule(
        cases,
        repeats=config.repeats,
        randomize_order=config.randomize_order,
        seed=config.seed,
    )

    records: list[RunRecord] = []
    completed = 0
    failed = 0

    for order_idx, (case, repeat_idx, condition) in enumerate(schedule):
        sys_text, sys_hash = system_prompts[condition]
        messages = [
            {"role": "system", "content": sys_text},
            {"role": "user", "content": case.prompt},
        ]
        run_id = f"{case.id}__r{repeat_idx}__{condition}"
        timestamp = _utc_now_iso()

        try:
            result = active_provider.complete(
                messages,
                model=config.model,
                temperature=config.temperature,
                top_p=config.top_p,
                max_tokens=config.max_tokens,
                timeout_seconds=config.timeout_seconds,
            )
            word_count = len(result.content.split())
            auto_check = run_automated_checks(case, result.content)
            records.append(
                RunRecord(
                    run_id=run_id,
                    case_id=case.id,
                    category=case.category,
                    repeat_index=repeat_idx,
                    execution_order=order_idx,
                    condition=condition,
                    system_prompt_sha256=sys_hash,
                    prompt=case.prompt,
                    response_text=result.content,
                    word_count=word_count,
                    latency_ms=result.latency_ms,
                    usage=result.usage,
                    finish_reason=result.finish_reason,
                    raw_response=result.raw_response,
                    error=None,
                    timestamp_utc=timestamp,
                    automated_check=auto_check,
                )
            )
            completed += 1
        except Exception as exc:
            records.append(
                RunRecord(
                    run_id=run_id,
                    case_id=case.id,
                    category=case.category,
                    repeat_index=repeat_idx,
                    execution_order=order_idx,
                    condition=condition,
                    system_prompt_sha256=sys_hash,
                    prompt=case.prompt,
                    response_text=None,
                    word_count=0,
                    latency_ms=0.0,
                    usage={},
                    finish_reason=None,
                    raw_response=None,
                    error=f"{type(exc).__name__}: {exc}",
                    timestamp_utc=timestamp,
                    automated_check=None,
                )
            )
            failed += 1

    experiment = ExperimentOutput(
        schema_version=SCHEMA_VERSION,
        experiment_id=f"exp_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}_{uuid.uuid4().hex[:8]}",
        created_utc=_utc_now_iso(),
        config=config.to_dict(),
        skill_sha256=loaded_skill.sha256,
        dataset_sha256=dataset_sha256,
        case_count=len(cases),
        completed_runs=completed,
        failed_runs=failed,
        records=records,
    )

    if output_path is not None:
        save_experiment(experiment, output_path)

    return experiment


def save_experiment(experiment: ExperimentOutput, path: str | Path) -> Path:
    """Write ExperimentOutput to disk as formatted JSON."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(experiment.to_dict(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return target


def load_experiment(path: str | Path) -> ExperimentOutput:
    """Load an ExperimentOutput JSON file from disk."""
    target = Path(path)
    if not target.exists():
        raise FileNotFoundError(f"Experiment file not found: {target}")
    data = json.loads(target.read_text(encoding="utf-8"))
    return ExperimentOutput.from_dict(data)
