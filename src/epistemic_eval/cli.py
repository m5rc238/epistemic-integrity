"""Command-line interface for Epistemic Integrity evaluation workflows."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from epistemic_eval.config import load_config, validate_config
from epistemic_eval.dataset import load_dataset
from epistemic_eval.providers import create_provider
from epistemic_eval.report import build_report_data, write_report
from epistemic_eval.runner import load_experiment, run_experiment
from epistemic_eval.scoring import (
    init_annotation_template,
    load_annotations,
    run_llm_judge,
)
from epistemic_eval.skill_loader import load_skill


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="epistemic-eval",
        description="Reproducible evaluation harness for the Epistemic Integrity skill.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # validate
    p_val = sub.add_parser("validate", help="Validate SKILL.md and the evaluation dataset.")
    p_val.add_argument("--skill", default="epistemic-integrity/SKILL.md")
    p_val.add_argument("--dataset", default="eval/dataset/cases.json")

    # run
    p_run = sub.add_parser("run", help="Run Condition A (baseline) vs Condition B (skill).")
    p_run.add_argument("--config", default=None, help="Optional JSON config file.")
    p_run.add_argument("--model", default=None, help="Model identifier.")
    p_run.add_argument("--api-base", default=None, help="OpenAI-compatible API base URL.")
    p_run.add_argument("--api-key-env", default=None, help="Env var holding the API key.")
    p_run.add_argument("--temperature", type=float, default=None)
    p_run.add_argument("--top-p", type=float, default=None)
    p_run.add_argument("--max-tokens", type=int, default=None)
    p_run.add_argument("--repeats", type=int, default=None)
    p_run.add_argument("--seed", type=int, default=None)
    p_run.add_argument("--no-randomize", action="store_true")
    p_run.add_argument("--skill", default=None)
    p_run.add_argument("--dataset", default=None)
    p_run.add_argument("--categories", nargs="*", default=None)
    p_run.add_argument("--case-ids", nargs="*", default=None)
    p_run.add_argument("--output", required=True, help="Output JSON path for raw experiment results.")

    # init-annotations
    p_ann = sub.add_parser(
        "init-annotations",
        help="Generate a structured human annotation workbook from experiment output.",
    )
    p_ann.add_argument("--experiment", required=True, help="Path to experiment JSON.")
    p_ann.add_argument("--dataset", default="eval/dataset/cases.json")
    p_ann.add_argument("--evaluator-id", default="human_reviewer_1")
    p_ann.add_argument("--unblind", action="store_true", help="Show baseline/skill labels (default: blinded).")
    p_ann.add_argument("--seed", type=int, default=42)
    p_ann.add_argument("--output", required=True, help="Output JSON path for human workbook.")

    # judge (optional secondary evaluator)
    p_judge = sub.add_parser(
        "judge",
        help="Run an optional secondary LLM judge (never treated as ground truth).",
    )
    p_judge.add_argument("--experiment", required=True)
    p_judge.add_argument("--dataset", default="eval/dataset/cases.json")
    p_judge.add_argument("--judge-model", required=True)
    p_judge.add_argument("--api-base", default=None)
    p_judge.add_argument("--api-key-env", default=None)
    p_judge.add_argument("--output", required=True)

    # report
    p_rep = sub.add_parser("report", help="Generate a Markdown (+ optional JSON) comparison report.")
    p_rep.add_argument("--experiment", required=True)
    p_rep.add_argument("--human-annotations", default=None)
    p_rep.add_argument("--judge-annotations", default=None)
    p_rep.add_argument("--output", required=True, help="Output Markdown report path.")
    p_rep.add_argument("--json-output", default=None, help="Optional JSON report path.")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "validate":
        skill = load_skill(args.skill)
        cases, ds_hash = load_dataset(args.dataset)
        print(
            f"OK: skill={skill.frontmatter['name']} (v{skill.frontmatter.get('metadata.version', 'n/a')}, "
            f"sha256={skill.sha256[:12]}), dataset={len(cases)} cases (sha256={ds_hash[:12]})"
        )
        return 0

    if args.command == "run":
        overrides = {
            "model": args.model,
            "api_base": args.api_base,
            "api_key_env": args.api_key_env,
            "temperature": args.temperature,
            "top_p": args.top_p,
            "max_tokens": args.max_tokens,
            "repeats": args.repeats,
            "seed": args.seed,
            "randomize_order": False if args.no_randomize else None,
            "skill_path": args.skill,
            "dataset_path": args.dataset,
            "categories": args.categories,
            "case_ids": args.case_ids,
        }
        cfg = load_config(config_path=args.config, overrides=overrides)
        validate_config(cfg, require_model=True, require_api_key=True)
        exp = run_experiment(cfg, output_path=args.output)
        print(
            f"Completed experiment {exp.experiment_id}: "
            f"{exp.completed_runs} succeeded, {exp.failed_runs} failed -> {args.output}"
        )
        return 0

    if args.command == "init-annotations":
        exp = load_experiment(args.experiment)
        cases, _ = load_dataset(args.dataset)
        workbook = init_annotation_template(
            exp,
            cases,
            evaluator_id=args.evaluator_id,
            blind=not args.unblind,
            seed=args.seed,
        )
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(workbook, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(
            f"Wrote human annotation workbook ({len(workbook['annotations'])} items, "
            f"blinded={workbook['blinded']}) -> {out_path}"
        )
        return 0

    if args.command == "judge":
        exp = load_experiment(args.experiment)
        cases, _ = load_dataset(args.dataset)
        cfg = load_config(
            overrides={
                "model": args.judge_model,
                "api_base": args.api_base,
                "api_key_env": args.api_key_env,
            }
        )
        validate_config(cfg, require_model=True, require_api_key=True)
        provider = create_provider(cfg)
        result = run_llm_judge(exp, cases, provider, judge_model=args.judge_model)
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(
            f"Wrote secondary LLM-judge annotations ({len(result['annotations'])} items) -> {out_path}"
        )
        return 0

    if args.command == "report":
        exp = load_experiment(args.experiment)
        human_anns = None
        judge_anns = None
        if args.human_annotations:
            human_anns, _ = load_annotations(args.human_annotations, experiment=exp)
        if args.judge_annotations:
            judge_anns, _ = load_annotations(args.judge_annotations, experiment=exp)
        data = build_report_data(
            exp,
            human_annotations=human_anns,
            llm_judge_annotations=judge_anns,
        )
        md_path, json_path = write_report(
            data,
            markdown_path=args.output,
            json_path=args.json_output,
        )
        print(f"Wrote report -> {md_path}" + (f" and {json_path}" if json_path else ""))
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
