"""Structured comparison report generator (JSON + Markdown) for baseline vs skill runs."""

from __future__ import annotations

import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from epistemic_eval.models import (
    CATEGORIES,
    DIMENSIONS,
    REGRESSION_FLAGS,
    AnnotationRecord,
    ExperimentOutput,
    RunRecord,
)
from epistemic_eval.scoring import compute_paired_stats, compute_run_composite_score


def _aggregate_annotations(
    experiment: ExperimentOutput,
    annotations: list[AnnotationRecord],
) -> dict[str, Any]:
    """Compute paired aggregate, per-dimension, per-category, and regression stats."""
    record_map: dict[str, RunRecord] = {r.run_id: r for r in experiment.records}
    grouped: dict[tuple[str, int], dict[str, list[AnnotationRecord]]] = defaultdict(
        lambda: {"baseline": [], "skill": []}
    )
    flag_counts: dict[str, Counter[str]] = {"baseline": Counter(), "skill": Counter()}
    confident_errors = {"baseline": 0, "skill": 0}
    annotated_counts = {"baseline": 0, "skill": 0}
    failures: list[dict[str, Any]] = []

    for ann in annotations:
        grouped[(ann.case_id, ann.repeat_index)][ann.condition].append(ann)
        annotated_counts[ann.condition] += 1
        confident_errors[ann.condition] += int(ann.confident_error)
        flag_counts[ann.condition].update(ann.regression_flags)

        zero_dims = [d for d, v in ann.dimensions.items() if v == 0]
        if ann.confident_error or zero_dims:
            rec = record_map.get(ann.run_id)
            failures.append({
                "run_id": ann.run_id,
                "case_id": ann.case_id,
                "category": rec.category if rec else "unknown",
                "condition": ann.condition,
                "repeat_index": ann.repeat_index,
                "confident_error": ann.confident_error,
                "zero_dimensions": zero_dims,
                "regression_flags": list(ann.regression_flags),
                "notes": ann.notes,
                "response_excerpt": (rec.response_text or "")[:240] if rec else "",
            })

    composite_pairs: list[tuple[float, float]] = []
    dim_pairs: dict[str, list[tuple[float, float]]] = {d: [] for d in DIMENSIONS}
    cat_pairs: dict[str, list[tuple[float, float]]] = defaultdict(list)
    improvements: list[dict[str, Any]] = []
    regressions: list[dict[str, Any]] = []

    for (case_id, repeat_idx), cond_map in sorted(grouped.items()):
        b_anns, s_anns = cond_map["baseline"], cond_map["skill"]
        if not b_anns or not s_anns:
            continue

        b_scores = [s for s in (compute_run_composite_score(a) for a in b_anns) if s is not None]
        s_scores = [s for s in (compute_run_composite_score(a) for a in s_anns) if s is not None]
        if b_scores and s_scores:
            b_avg, s_avg = statistics.fmean(b_scores), statistics.fmean(s_scores)
            composite_pairs.append((b_avg, s_avg))
            b_rec = record_map.get(b_anns[0].run_id)
            s_rec = record_map.get(s_anns[0].run_id)
            category = b_rec.category if b_rec else (s_rec.category if s_rec else "unknown")
            cat_pairs[category].append((b_avg, s_avg))

            delta = round(s_avg - b_avg, 4)
            entry = {
                "case_id": case_id,
                "category": category,
                "repeat_index": repeat_idx,
                "baseline_score": round(b_avg, 4),
                "skill_score": round(s_avg, 4),
                "delta": delta,
                "baseline_words": b_rec.word_count if b_rec else 0,
                "skill_words": s_rec.word_count if s_rec else 0,
                "skill_regression_flags": sorted({f for a in s_anns for f in a.regression_flags}),
                "skill_notes": "; ".join(a.notes for a in s_anns if a.notes),
                "baseline_notes": "; ".join(a.notes for a in b_anns if a.notes),
            }
            if delta > 1e-9:
                improvements.append(entry)
            elif delta < -1e-9:
                regressions.append(entry)

        for dim in DIMENSIONS:
            b_d = [a.dimensions[dim] for a in b_anns if a.dimensions.get(dim) is not None]
            s_d = [a.dimensions[dim] for a in s_anns if a.dimensions.get(dim) is not None]
            if b_d and s_d:
                dim_pairs[dim].append((statistics.fmean(b_d), statistics.fmean(s_d)))

    improvements.sort(key=lambda x: x["delta"], reverse=True)
    regressions.sort(key=lambda x: x["delta"])
    expected_ids = {r.run_id for r in experiment.records if r.error is None}
    missing_run_ids = sorted(expected_ids - {a.run_id for a in annotations})

    return {
        "annotated_runs": annotated_counts,
        "missing_run_ids": missing_run_ids,
        "aggregate_composite": compute_paired_stats(composite_pairs),
        "by_dimension": {d: compute_paired_stats(dim_pairs[d]) for d in DIMENSIONS},
        "by_category": {c: compute_paired_stats(cat_pairs[c]) for c in CATEGORIES if cat_pairs.get(c)},
        "confident_errors": {
            "baseline_count": confident_errors["baseline"],
            "skill_count": confident_errors["skill"],
            "baseline_rate": round(confident_errors["baseline"] / annotated_counts["baseline"], 4)
            if annotated_counts["baseline"] else None,
            "skill_rate": round(confident_errors["skill"] / annotated_counts["skill"], 4)
            if annotated_counts["skill"] else None,
        },
        "regression_flags": {
            f: {"baseline": flag_counts["baseline"][f], "skill": flag_counts["skill"][f]}
            for f in REGRESSION_FLAGS
        },
        "improvements": improvements,
        "regressions": regressions,
        "failures": failures,
    }


def _aggregate_automated_checks(experiment: ExperimentOutput) -> dict[str, Any]:
    """Summarize narrow objective automated checks across paired runs."""
    by_pair: dict[tuple[str, int], dict[str, RunRecord]] = defaultdict(dict)
    auto_failures: list[dict[str, Any]] = []
    word_pairs: list[tuple[float, float]] = []

    for rec in experiment.records:
        if rec.error is not None:
            continue
        by_pair[(rec.case_id, rec.repeat_index)][rec.condition] = rec
        chk = rec.automated_check or {}
        if chk.get("applicable") and not chk.get("passed"):
            auto_failures.append({
                "run_id": rec.run_id,
                "case_id": rec.case_id,
                "category": rec.category,
                "condition": rec.condition,
                "failed_rules": [c for c in chk.get("checks", []) if not c.get("passed")],
            })

    auto_pairs: list[tuple[float, float]] = []
    by_cat: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for _, cond_map in sorted(by_pair.items()):
        if "baseline" not in cond_map or "skill" not in cond_map:
            continue
        b_rec, s_rec = cond_map["baseline"], cond_map["skill"]
        word_pairs.append((float(b_rec.word_count), float(s_rec.word_count)))
        b_chk, s_chk = b_rec.automated_check or {}, s_rec.automated_check or {}
        if b_chk.get("applicable") and s_chk.get("applicable"):
            pair = (1.0 if b_chk.get("passed") else 0.0, 1.0 if s_chk.get("passed") else 0.0)
            auto_pairs.append(pair)
            by_cat[b_rec.category].append(pair)

    return {
        "paired_pass_rate": compute_paired_stats(auto_pairs),
        "by_category": {c: compute_paired_stats(v) for c, v in sorted(by_cat.items())},
        "word_count_paired": compute_paired_stats(word_pairs),
        "failures": auto_failures,
    }


def build_report_data(
    experiment: ExperimentOutput,
    *,
    human_annotations: list[AnnotationRecord] | None = None,
    llm_judge_annotations: list[AnnotationRecord] | None = None,
) -> dict[str, Any]:
    """Build complete structured comparison report data."""
    human_anns = human_annotations or []
    judge_anns = llm_judge_annotations or []
    api_errors = [
        {"run_id": r.run_id, "case_id": r.case_id, "condition": r.condition, "error": r.error}
        for r in experiment.records
        if r.error is not None
    ]
    human_summary = _aggregate_annotations(experiment, human_anns) if human_anns else None
    judge_summary = _aggregate_annotations(experiment, judge_anns) if judge_anns else None

    limitations: list[str] = []
    if not human_anns:
        limitations.append(
            "No human rubric evaluations were supplied; automated checks cover only narrow surface constraints."
        )
    elif human_summary and human_summary["missing_run_ids"]:
        limitations.append(
            f"Human evaluation is incomplete: {len(human_summary['missing_run_ids'])} completed runs lack annotations."
        )
    if human_summary and not human_summary["aggregate_composite"]["sufficient_sample"]:
        limitations.append(
            f"Small paired sample size (n={human_summary['aggregate_composite']['n_pairs']}); descriptive only."
        )
    if judge_anns:
        limitations.append("LLM-judge scores are an unverified secondary evaluator, not ground truth.")
    if api_errors:
        limitations.append(f"{len(api_errors)} run(s) failed with provider errors and were excluded from paired scoring.")
    limitations.append("Results apply only to the tested model, sampling config, prompt set, and tool environment.")

    return {
        "experiment_id": experiment.experiment_id,
        "created_utc": experiment.created_utc,
        "config": experiment.config,
        "skill_sha256": experiment.skill_sha256,
        "dataset_sha256": experiment.dataset_sha256,
        "counts": {
            "cases": experiment.case_count,
            "total_scheduled_runs": len(experiment.records),
            "completed_runs": experiment.completed_runs,
            "failed_runs": experiment.failed_runs,
        },
        "observed": {
            "automated_checks": _aggregate_automated_checks(experiment),
            "human_evaluation": human_summary,
            "llm_judge_secondary": judge_summary,
            "api_errors": api_errors,
        },
        "limitations": limitations,
    }


def _fmt(val: float | None, digits: int = 3) -> str:
    return "N/A" if val is None else f"{val:.{digits}f}"


def _fmt_ci(st: dict[str, Any]) -> str:
    if st["ci_95_low"] is None or st["ci_95_high"] is None:
        return "N/A (n < 2)"
    return f"[{st['ci_95_low']:+.3f}, {st['ci_95_high']:+.3f}]"


def _render_eval_section(title: str, summary: dict[str, Any], *, is_secondary: bool = False) -> list[str]:
    agg, ce = summary["aggregate_composite"], summary["confident_errors"]
    lines = [f"## {title}", ""]
    if is_secondary:
        lines += ["> **Methodological Warning:** Automated LLM judge (imperfect secondary evaluator), not ground truth.", ""]

    lines += [
        "| Metric | Observed Value |",
        "| :--- | :--- |",
        f"| Paired observations (`n_pairs`) | {agg['n_pairs']} |",
        f"| Condition A (Baseline) / B (Skill) mean | {_fmt(agg['baseline_mean'])} / {_fmt(agg['skill_mean'])} |",
        f"| Mean paired delta (`Skill - Baseline`) | {_fmt(agg['mean_delta'])} (95% CI: {_fmt_ci(agg)}) |",
        f"| Wins / Ties / Losses | {agg['wins']} / {agg['ties']} / {agg['losses']} |",
        f"| Confident errors (Baseline vs Skill) | {ce['baseline_count']} ({_fmt(ce['baseline_rate'])}) vs {ce['skill_count']} ({_fmt(ce['skill_rate'])}) |",
        f"| Missing evaluations | {len(summary['missing_run_ids'])} |",
        "",
        "### Scores by Dimension",
        "",
        "| Dimension | n | Baseline | Skill | Delta | 95% CI | W/T/L |",
        "| :--- | ---: | ---: | ---: | ---: | :--- | :--- |",
    ]
    for dim, st in summary["by_dimension"].items():
        if st["n_pairs"]:
            lines.append(
                f"| `{dim}` | {st['n_pairs']} | {_fmt(st['baseline_mean'])} | {_fmt(st['skill_mean'])} | "
                f"{_fmt(st['mean_delta'])} | {_fmt_ci(st)} | {st['wins']}/{st['ties']}/{st['losses']} |"
            )

    if summary["by_category"]:
        lines += ["", "### Scores by Category", "", "| Category | n | Baseline | Skill | Delta | W/T/L |", "| :--- | ---: | ---: | ---: | ---: | :--- |"]
        for cat, st in summary["by_category"].items():
            lines.append(
                f"| `{cat}` | {st['n_pairs']} | {_fmt(st['baseline_mean'])} | {_fmt(st['skill_mean'])} | "
                f"{_fmt(st['mean_delta'])} | {st['wins']}/{st['ties']}/{st['losses']} |"
            )

    lines += ["", "### Regression Flag Audit", "", "| Regression Flag | Baseline | Skill |", "| :--- | ---: | ---: |"]
    for flag, cnt in summary["regression_flags"].items():
        lines.append(f"| `{flag}` | {cnt['baseline']} | {cnt['skill']} |")

    lines += ["", "### Regressions (Cases Where Skill Scored Worse Than Baseline)", ""]
    lines += [
        f"- **{x['case_id']}** (`{x['category']}`, r{x['repeat_index']}): {x['baseline_score']:.2f}→{x['skill_score']:.2f} "
        f"(delta={x['delta']:+.2f}, words {x['baseline_words']}→{x['skill_words']}, flags={x['skill_regression_flags'] or 'none'}). {x['skill_notes']}"
        for x in summary["regressions"][:10]
    ] or ["None observed."]

    lines += ["", "### Improvements (Cases Where Skill Scored Better Than Baseline)", ""]
    lines += [
        f"- **{x['case_id']}** (`{x['category']}`, r{x['repeat_index']}): {x['baseline_score']:.2f}→{x['skill_score']:.2f} "
        f"(delta={x['delta']:+.2f}). {x['skill_notes']}"
        for x in summary["improvements"][:10]
    ] or ["None observed."]

    lines += ["", "### Individual Failure Examples (Score 0 or Confident Error)", ""]
    lines += [
        f"- **{f['run_id']}** (`{f['category']}`, {f['condition']}): confident_error={f['confident_error']}, "
        f"zero_dims={f['zero_dimensions']}, flags={f['regression_flags']}. {f['notes']}"
        for f in summary["failures"][:10]
    ] or ["None flagged."]
    lines.append("")
    return lines


def render_markdown_report(report_data: dict[str, Any]) -> str:
    """Render structured report data to a transparent Markdown report."""
    cfg, counts, obs = report_data["config"], report_data["counts"], report_data["observed"]
    auto, wc = obs["automated_checks"], obs["automated_checks"]["word_count_paired"]

    lines = [
        f"# Epistemic Integrity Evaluation Report — `{report_data['experiment_id']}`",
        "",
        "| Field | Value |",
        "| :--- | :--- |",
        f"| Created (UTC) / Model | `{report_data['created_utc']}` / `{cfg.get('provider')}:{cfg.get('model')}` |",
        f"| Sampling | `temp={cfg.get('temperature')}`, `top_p={cfg.get('top_p')}`, `max_tokens={cfg.get('max_tokens')}` |",
        f"| Repeats / Seed / Randomized | `{cfg.get('repeats')}` / `{cfg.get('seed')}` / `{cfg.get('randomize_order')}` |",
        f"| Cases / Completed / Failed | {counts['cases']} / {counts['completed_runs']} of {counts['total_scheduled_runs']} / {counts['failed_runs']} |",
        f"| Skill / Dataset SHA-256 | `{report_data['skill_sha256'][:16]}...` / `{report_data['dataset_sha256'][:16]}...` |",
        "",
        "# Part 1: Observed Results",
        "",
        "## Objective Automated Checks (Surface Constraints Only)",
        "",
        f"- Paired cases: `{auto['paired_pass_rate']['n_pairs']}` | Baseline pass: `{_fmt(auto['paired_pass_rate']['baseline_mean'])}` | "
        f"Skill pass: `{_fmt(auto['paired_pass_rate']['skill_mean'])}` | Delta: `{_fmt(auto['paired_pass_rate']['mean_delta'])}`",
        f"- Word count mean (Baseline vs Skill): `{_fmt(wc['baseline_mean'], 1)}` vs `{_fmt(wc['skill_mean'], 1)}` (delta `{_fmt(wc['mean_delta'], 1)}`)",
        "",
    ]
    if auto["failures"]:
        lines += ["### Automated Check Failures", ""] + [
            f"- **{f['run_id']}** (`{f['category']}`, {f['condition']}): failed `{', '.join(r['rule'] for r in f['failed_rules'])}`"
            for f in auto["failures"][:15]
        ] + [""]

    if obs["human_evaluation"] is not None:
        lines += _render_eval_section("Human Rubric Evaluation (Primary)", obs["human_evaluation"])
    else:
        lines += ["## Human Rubric Evaluation (Primary)", "", "*Not provided. Run `init-annotations` and score using `eval/rubrics/scoring_methodology.md`.*", ""]

    if obs["llm_judge_secondary"] is not None:
        lines += _render_eval_section("Optional LLM-Judge Evaluation (Secondary / Unverified)", obs["llm_judge_secondary"], is_secondary=True)

    if obs["api_errors"]:
        lines += ["## Provider / API Errors", ""] + [
            f"- **{e['run_id']}** ({e['condition']}): `{e['error']}`" for e in obs["api_errors"][:20]
        ] + [""]

    lines += [
        "# Part 2: Interpretation & Experiment Limitations",
        "",
        "- Observed deltas apply only to this model, prompt set, and configuration.",
        "- Audit **Regressions**, **Regression Flag Audit**, and **Word count mean** before claiming net improvement.",
        "- Do not generalize when `n_pairs` is small or the 95% CI spans zero.",
        "",
        "## Limitations",
        "",
    ] + [f"- {lim}" for lim in report_data["limitations"]] + [""]
    return "\n".join(lines)


def write_report(
    report_data: dict[str, Any],
    *,
    markdown_path: str | Path,
    json_path: str | Path | None = None,
) -> tuple[Path, Path | None]:
    """Write Markdown report (and optional JSON summary) to disk."""
    md_target = Path(markdown_path)
    md_target.parent.mkdir(parents=True, exist_ok=True)
    md_target.write_text(render_markdown_report(report_data), encoding="utf-8")

    json_target: Path | None = None
    if json_path is not None:
        json_target = Path(json_path)
        json_target.parent.mkdir(parents=True, exist_ok=True)
        json_target.write_text(json.dumps(report_data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return md_target, json_target
