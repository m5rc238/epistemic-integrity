"""Paired comparison report (JSON + Markdown). Unit of analysis: the case."""

from __future__ import annotations

import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from epistemic_eval.annotate import Annotation
from epistemic_eval.data import CONTRASTS, DIMENSIONS, REGRESSION_FLAGS
from epistemic_eval.runner import Experiment
from epistemic_eval.stats import MIN_N_FOR_CI, holm, paired_summary, sign_test_p


def applicable_contrasts(conditions: list[str]) -> list[tuple[str, str]]:
    return [(t, c) for t, c in CONTRASTS if t in conditions and c in conditions]


def _group_annotations(
    exp: Experiment, anns: list[Annotation]
) -> dict[str, dict[str, list[Annotation]]]:
    """case_id -> condition -> annotations (across repeats and annotators)."""
    out: dict[str, dict[str, list[Annotation]]] = defaultdict(lambda: defaultdict(list))
    for a in anns:
        run = exp.runs[a.run_id]
        out[run.case_id][run.condition].append(a)
    return out


def _dim_means(anns: list[Annotation]) -> dict[str, float]:
    vals: dict[str, list[int]] = defaultdict(list)
    for a in anns:
        for d, v in a.dimensions.items():
            if v is not None:
                vals[d].append(v)
    return {d: statistics.fmean(v) for d, v in vals.items()}


def _compare_annotations(
    exp: Experiment, anns: list[Annotation], treatment: str, control: str, seed: int
) -> dict[str, Any]:
    grouped = _group_annotations(exp, anns)
    composite: list[tuple[float, float]] = []
    by_dim: dict[str, list[tuple[float, float]]] = defaultdict(list)
    by_cat: dict[str, Counter[str]] = defaultdict(Counter)
    ce_only_t = ce_only_c = 0
    ce_counts = Counter()
    flags = {treatment: Counter(), control: Counter()}
    case_rows: list[dict[str, Any]] = []
    categories = {r.case_id: r.category for r in exp.runs.values()}

    for case_id, conds in sorted(grouped.items()):
        for cond in (treatment, control):
            for a in conds.get(cond, []):
                flags[cond].update(a.regression_flags)
                ce_counts[cond] += int(a.confident_error)
        t_anns, c_anns = conds.get(treatment), conds.get(control)
        if not t_anns or not c_anns:
            continue
        t_dims, c_dims = _dim_means(t_anns), _dim_means(c_anns)
        shared = sorted(set(t_dims) & set(c_dims))
        if not shared:
            continue
        for d in shared:
            by_dim[d].append((c_dims[d], t_dims[d]))
        c_score = statistics.fmean(c_dims[d] for d in shared)
        t_score = statistics.fmean(t_dims[d] for d in shared)
        composite.append((c_score, t_score))
        delta = t_score - c_score
        by_cat[categories.get(case_id, "unknown")]["win" if delta > 1e-9 else "loss" if delta < -1e-9 else "tie"] += 1

        t_ce = any(a.confident_error for a in t_anns)
        c_ce = any(a.confident_error for a in c_anns)
        ce_only_t += int(t_ce and not c_ce)
        ce_only_c += int(c_ce and not t_ce)
        case_rows.append({
            "case_id": case_id,
            "category": categories.get(case_id, "unknown"),
            "control": round(c_score, 3),
            "treatment": round(t_score, 3),
            "delta": round(delta, 3),
            "treatment_flags": sorted({f for a in t_anns for f in a.regression_flags}),
            "treatment_notes": "; ".join(a.notes for a in t_anns if a.notes),
        })

    dim_stats = {d: paired_summary(by_dim[d], seed=seed) for d in DIMENSIONS if by_dim.get(d)}
    adjusted = holm({d: s["sign_p"] for d, s in dim_stats.items()})
    for d, s in dim_stats.items():
        s["sign_p_holm"] = adjusted[d]

    return {
        "composite": paired_summary(composite, seed=seed),
        "by_dimension": dim_stats,
        "by_category_wtl": {k: dict(v) for k, v in sorted(by_cat.items())},
        "confident_errors": {
            "treatment_total": ce_counts[treatment],
            "control_total": ce_counts[control],
            "cases_only_treatment": ce_only_t,
            "cases_only_control": ce_only_c,
            "sign_p": sign_test_p(ce_only_c, ce_only_t),
        },
        "regression_flags": {f: {"treatment": flags[treatment][f], "control": flags[control][f]} for f in REGRESSION_FLAGS},
        "regressions": sorted((r for r in case_rows if r["delta"] < 0), key=lambda r: r["delta"]),
        "improvements": sorted((r for r in case_rows if r["delta"] > 0), key=lambda r: -r["delta"]),
    }


def _case_level(exp: Experiment, cond: str, value) -> dict[str, float]:
    """Average a per-run value over repeats within each case for one condition."""
    vals: dict[str, list[float]] = defaultdict(list)
    for r in exp.runs.values():
        if r.ok and r.condition == cond:
            v = value(r)
            if v is not None:
                vals[r.case_id].append(float(v))
    return {k: statistics.fmean(v) for k, v in vals.items()}


def _pair(control: dict[str, float], treatment: dict[str, float]) -> list[tuple[float, float]]:
    return [(control[k], treatment[k]) for k in sorted(control) if k in treatment]


def build_report_data(
    exp: Experiment,
    *,
    human: list[Annotation] | None = None,
    judge: list[Annotation] | None = None,
    seed: int = 0,
) -> dict[str, Any]:
    human, judge = human or [], judge or []
    cfg = exp.header["config"]
    contrasts = applicable_contrasts(exp.conditions)
    ok_runs = [r for r in exp.runs.values() if r.ok]
    failed_runs = [r for r in exp.runs.values() if not r.ok]

    comparisons = []
    for t, c in contrasts:
        auto = lambda r: None if r.automated_check is None else float(r.automated_check["passed"])  # noqa: E731
        comparisons.append({
            "treatment": t,
            "control": c,
            "automated_pass_rate": paired_summary(_pair(_case_level(exp, c, auto), _case_level(exp, t, auto)), seed=seed),
            "word_count": paired_summary(
                _pair(_case_level(exp, c, lambda r: r.word_count), _case_level(exp, t, lambda r: r.word_count)), seed=seed
            ),
            "human": _compare_annotations(exp, human, t, c, seed) if human else None,
            "judge": _compare_annotations(exp, judge, t, c, seed) if judge else None,
        })

    scored = {a.run_id for a in human}
    limitations: list[str] = []
    primary = comparisons[0] if comparisons else None
    if not contrasts or contrasts[0] != ("skill", "placebo"):
        limitations.append(
            "No skill-vs-placebo contrast: any difference from baseline may come from adding *any* long, "
            "careful system prompt rather than from this skill's content."
        )
    if not human:
        limitations.append("No human scores supplied: there is no primary result. Automated checks are surface-level only.")
    else:
        missing = len([r for r in ok_runs if r.run_id not in scored])
        if missing:
            limitations.append(f"{missing} of {len(ok_runs)} successful runs have no human score.")
        if primary and primary["human"] and primary["human"]["composite"]["n"] < MIN_N_FOR_CI:
            limitations.append(f"Fewer than {MIN_N_FOR_CI} paired cases in the primary contrast; results are anecdotal.")
    if judge:
        limitations.append("LLM-judge results are a secondary signal and may share biases with the generation model.")
    if failed_runs:
        limitations.append(f"{len(failed_runs)} run(s) failed and are excluded; rerun with --resume to retry them.")
    if cfg.get("repeats", 1) > 1 and cfg.get("temperature", 0) == 0:
        limitations.append("Repeats at temperature 0 are near-duplicates; they add cost, not evidence.")
    limitations.append(
        "Per-dimension p-values are exploratory (Holm-adjusted within each contrast); per-category results "
        "are win/tie/loss counts on ~3 cases each and should not be interpreted."
    )
    limitations.append("Results apply only to this model, sampling config, case set, and tool environment.")

    return {
        "experiment_id": exp.header["experiment_id"],
        "created_utc": exp.header["created_utc"],
        "config": cfg,
        "dataset_sha256": exp.header["dataset_sha256"],
        "prompt_sha256": exp.header["prompt_sha256"],
        "counts": {
            "cases": len(exp.header["case_ids"]),
            "runs_ok": len(ok_runs),
            "runs_failed": len(failed_runs),
            "human_annotations": len(human),
            "judge_annotations": len(judge),
        },
        "primary": {"treatment": primary["treatment"], "control": primary["control"]} if primary else None,
        "comparisons": comparisons,
        "failed_runs": [{"run_id": r.run_id, "error": r.error} for r in failed_runs],
        "limitations": limitations,
    }


# ---------- Markdown ----------

def _num(v: float | None, d: int = 2) -> str:
    return "—" if v is None else f"{v:.{d}f}"


def _delta(v: float | None, d: int = 2) -> str:
    return "—" if v is None else f"{v:+.{d}f}"


def _p(v: float | None) -> str:
    return "—" if v is None else ("<0.001" if v < 0.001 else f"{v:.3f}")


def _ci(s: dict[str, Any], d: int = 2) -> str:
    return f"[{s['ci95'][0]:+.{d}f}, {s['ci95'][1]:+.{d}f}]" if s.get("ci95") else f"— (n<{MIN_N_FOR_CI})"


def _summary_row(label: str, s: dict[str, Any], d: int = 2) -> str:
    return (
        f"| {label} | {s['n']} | {_num(s['control_mean'], d)} | {_num(s['treatment_mean'], d)} | "
        f"{_delta(s['mean_delta'], d)} | {_ci(s, d)} | {s['wins']}/{s['ties']}/{s['losses']} | {_p(s['sign_p'])} |"
    )


TABLE_HEAD = [
    "| Metric | n cases | Control | Treatment | Δ | 95% CI (bootstrap) | W/T/L | Sign-test p |",
    "| :--- | ---: | ---: | ---: | ---: | :--- | :--- | ---: |",
]


def _render_scores(title: str, r: dict[str, Any]) -> list[str]:
    lines = [f"#### {title}", "", *TABLE_HEAD, _summary_row("**Composite (primary metric)**", r["composite"])]
    ce = r["confident_errors"]
    lines += [
        "",
        f"Confident errors: control {ce['control_total']}, treatment {ce['treatment_total']} "
        f"(cases with errors only under control/treatment: {ce['cases_only_control']}/{ce['cases_only_treatment']}, "
        f"sign-test p {_p(ce['sign_p'])}).",
        "",
        "Per dimension (exploratory; Holm-adjusted p):",
        "",
        "| Dimension | n | Control | Treatment | Δ | W/T/L | p (Holm) |",
        "| :--- | ---: | ---: | ---: | ---: | :--- | ---: |",
    ]
    for d, s in r["by_dimension"].items():
        lines.append(
            f"| `{d}` | {s['n']} | {_num(s['control_mean'])} | {_num(s['treatment_mean'])} | "
            f"{_delta(s['mean_delta'])} | {s['wins']}/{s['ties']}/{s['losses']} | {_p(s['sign_p_holm'])} |"
        )
    lines += ["", "Regression flags (control → treatment): " + (", ".join(
        f"`{f}` {c['control']}→{c['treatment']}" for f, c in r["regression_flags"].items() if c["control"] or c["treatment"]
    ) or "none"), ""]
    lines += ["Worst regressions (treatment scored lower):", ""]
    lines += [
        f"- **{x['case_id']}** ({x['category']}): {x['control']:.2f} → {x['treatment']:.2f}"
        f"{' flags=' + ','.join(x['treatment_flags']) if x['treatment_flags'] else ''}"
        f"{'. ' + x['treatment_notes'] if x['treatment_notes'] else ''}"
        for x in r["regressions"][:10]
    ] or ["- none"]
    lines += ["", "Category win/tie/loss counts (descriptive only): " + (", ".join(
        f"{k} {v.get('win', 0)}/{v.get('tie', 0)}/{v.get('loss', 0)}" for k, v in r["by_category_wtl"].items()
    ) or "none"), ""]
    return lines


def render_markdown(data: dict[str, Any]) -> str:
    cfg, counts = data["config"], data["counts"]
    lines = [
        f"# Evaluation report `{data['experiment_id']}`",
        "",
        f"- Model: `{cfg.get('model')}` · temperature {cfg.get('temperature')} · max_tokens {cfg.get('max_tokens')} · repeats {cfg.get('repeats')}",
        f"- Conditions: {', '.join(f'`{c}`' for c in cfg.get('conditions', []))}",
        f"- Cases {counts['cases']} · runs ok {counts['runs_ok']} · failed {counts['runs_failed']} · "
        f"human annotations {counts['human_annotations']} · judge annotations {counts['judge_annotations']}",
        f"- Dataset sha256 `{data['dataset_sha256'][:12]}…`",
        "",
    ]
    if data["primary"]:
        lines += [
            f"**Primary contrast:** `{data['primary']['treatment']}` vs `{data['primary']['control']}`, "
            "human composite score, unit = case. Everything else is secondary.",
            "",
        ]
    lines += ["## Limitations (read first)", ""] + [f"- {x}" for x in data["limitations"]] + [""]

    for i, comp in enumerate(data["comparisons"]):
        t, c = comp["treatment"], comp["control"]
        tag = " (primary)" if i == 0 else ""
        lines += [f"## `{t}` vs `{c}`{tag}", "", "#### Surface measures", "", *TABLE_HEAD]
        lines.append(_summary_row("Automated check pass rate", comp["automated_pass_rate"]))
        lines.append(_summary_row("Word count", comp["word_count"], 0))
        lines.append("")
        if comp["human"]:
            lines += _render_scores("Human scores", comp["human"])
        else:
            lines += ["#### Human scores", "", "_Not provided._", ""]
        if comp["judge"]:
            lines += _render_scores("LLM-judge scores (secondary, not ground truth)", comp["judge"])

    if data["failed_runs"]:
        lines += ["## Failed runs", ""] + [f"- `{f['run_id']}`: {f['error']}" for f in data["failed_runs"][:20]] + [""]
    return "\n".join(lines)


def write_report(data: dict[str, Any], markdown_path: str | Path, json_path: str | Path | None = None) -> None:
    md = Path(markdown_path)
    md.parent.mkdir(parents=True, exist_ok=True)
    md.write_text(render_markdown(data), encoding="utf-8")
    if json_path:
        jp = Path(json_path)
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
