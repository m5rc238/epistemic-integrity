"""Command-line interface for the Epistemic Integrity evaluation harness."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Sequence

from epistemic_eval.annotate import key_path_for, load_annotations, make_sheet, run_llm_judge
from epistemic_eval.data import (
    CONDITION_SOURCES,
    DEFAULT_CONDITIONS,
    build_system_prompts,
    load_dataset,
)
from epistemic_eval.provider import Provider
from epistemic_eval.report import build_report_data, write_report
from epistemic_eval.runner import load_experiment, run_experiment

DEFAULT_DATASET = "eval/dataset/cases.json"
DEFAULT_API_BASE = "https://api.openai.com/v1"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="epistemic-eval",
        description="Paired evaluation harness for testing the Epistemic Integrity skill.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # validate
    p_val = sub.add_parser("validate", help="Validate prompt files and the evaluation dataset.")
    p_val.add_argument("--dataset", default=DEFAULT_DATASET)
    p_val.add_argument("--conditions", nargs="+", default=list(CONDITION_SOURCES))

    # run
    p_run = sub.add_parser("run", help="Run conditions on the dataset, saving JSONL incrementally.")
    p_run.add_argument("--model", required=True, help="Model identifier.")
    p_run.add_argument("--api-base", default=None, help=f"OpenAI-compatible base URL (default: {DEFAULT_API_BASE}).")
    p_run.add_argument("--api-key-env", default="EPISTEMIC_EVAL_API_KEY", help="Env var holding the API key.")
    p_run.add_argument("--conditions", nargs="+", default=list(DEFAULT_CONDITIONS), choices=sorted(CONDITION_SOURCES))
    p_run.add_argument("--dataset", default=DEFAULT_DATASET)
    p_run.add_argument("--categories", nargs="+", default=None)
    p_run.add_argument("--case-ids", nargs="+", default=None)
    p_run.add_argument("--temperature", type=float, default=0.0)
    p_run.add_argument("--max-tokens", type=int, default=1024)
    p_run.add_argument("--repeats", type=int, default=1)
    p_run.add_argument("--seed", type=int, default=42, help="Seed for execution-order shuffling.")
    p_run.add_argument("--api-seed", type=int, default=None, help="Optional seed sent to the API (best-effort).")
    p_run.add_argument("--no-randomize", action="store_true")
    p_run.add_argument("--reasoning-model", action="store_true", help="Omit temperature and send max_completion_tokens.")
    p_run.add_argument("--timeout", type=float, default=60.0)
    p_run.add_argument("--resume", action="store_true", help="Resume an existing JSONL output file.")
    p_run.add_argument("--output", required=True, help="Output JSONL path.")

    # make-sheet
    p_sheet = sub.add_parser("make-sheet", help="Create a blinded human scoring sheet and separate key file.")
    p_sheet.add_argument("--experiment", required=True, help="Path to experiment JSONL.")
    p_sheet.add_argument("--dataset", default=DEFAULT_DATASET)
    p_sheet.add_argument("--evaluator-id", default="reviewer_1")
    p_sheet.add_argument("--seed", type=int, default=42)
    p_sheet.add_argument("--output", required=True, help="Output JSON path for the blinded sheet.")

    # judge
    p_judge = sub.add_parser("judge", help="Run an optional secondary LLM judge (not ground truth).")
    p_judge.add_argument("--experiment", required=True)
    p_judge.add_argument("--dataset", default=DEFAULT_DATASET)
    p_judge.add_argument("--judge-model", required=True)
    p_judge.add_argument("--api-base", default=None)
    p_judge.add_argument("--api-key-env", default="EPISTEMIC_EVAL_API_KEY")
    p_judge.add_argument("--reasoning-model", action="store_true")
    p_judge.add_argument("--timeout", type=float, default=60.0)
    p_judge.add_argument("--output", required=True)

    # report
    p_rep = sub.add_parser("report", help="Generate a Markdown (+ optional JSON) comparison report.")
    p_rep.add_argument("--experiment", required=True)
    p_rep.add_argument("--human", nargs="+", default=None, help="One or more scored human sheet JSON files.")
    p_rep.add_argument("--judge", nargs="+", default=None, help="One or more LLM-judge JSON files (secondary).")
    p_rep.add_argument("--output", required=True, help="Output Markdown report path.")
    p_rep.add_argument("--json-output", default=None, help="Optional JSON report path.")

    return parser


def _write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.command == "validate":
        cases, ds_hash = load_dataset(args.dataset)
        prompts = build_system_prompts(args.conditions)
        lengths = ", ".join(f"{c}={len(p)}c" for c, p in prompts.items())
        print(f"OK: {len(cases)} cases (sha256={ds_hash[:12]}), prompts: {lengths}")
        return 0

    if args.command == "run":
        cases, ds_hash = load_dataset(args.dataset)
        if args.categories:
            cats = set(args.categories)
            cases = [c for c in cases if c.category in cats]
        if args.case_ids:
            ids = set(args.case_ids)
            cases = [c for c in cases if c.id in ids]
        if not cases:
            raise ValueError("No evaluation cases matched the given filters.")

        prompts = build_system_prompts(args.conditions)
        api_base = args.api_base or os.environ.get("EPISTEMIC_EVAL_API_BASE") or DEFAULT_API_BASE
        provider = Provider(
            api_base=api_base,
            api_key_env=args.api_key_env,
            reasoning_model=args.reasoning_model,
        )
        config = {
            "model": args.model,
            "api_base": api_base,
            "temperature": args.temperature,
            "max_tokens": args.max_tokens,
            "repeats": args.repeats,
            "seed": args.seed,
            "api_seed": args.api_seed,
            "randomize": not args.no_randomize,
            "reasoning_model": args.reasoning_model,
            "timeout": args.timeout,
        }
        exp = run_experiment(
            cases=cases,
            dataset_sha256=ds_hash,
            system_prompts=prompts,
            provider=provider,
            config=config,
            output_path=args.output,
            resume=args.resume,
            log=lambda msg: print(msg, file=sys.stderr),
        )
        ok = sum(r.ok for r in exp.runs.values())
        failed = len(exp.runs) - ok
        print(f"Done {exp.header['experiment_id']}: {ok} ok, {failed} failed -> {args.output}")
        return 0

    if args.command == "make-sheet":
        exp = load_experiment(args.experiment)
        cases, _ = load_dataset(args.dataset)
        sheet, key = make_sheet(exp, cases, evaluator_id=args.evaluator_id, seed=args.seed)
        out = Path(args.output)
        kp = key_path_for(out)
        _write_json(out, sheet)
        _write_json(kp, key)
        print(f"Wrote blinded sheet ({len(sheet['annotations'])} items) -> {out}")
        print(f"Wrote unblinding key (do not open while scoring) -> {kp}")
        return 0

    if args.command == "judge":
        exp = load_experiment(args.experiment)
        cases, _ = load_dataset(args.dataset)
        api_base = args.api_base or os.environ.get("EPISTEMIC_EVAL_API_BASE") or DEFAULT_API_BASE
        provider = Provider(
            api_base=api_base,
            api_key_env=args.api_key_env,
            reasoning_model=args.reasoning_model,
        )
        result = run_llm_judge(
            exp,
            cases,
            provider,
            judge_model=args.judge_model,
            timeout=args.timeout,
            log=lambda msg: print(msg, file=sys.stderr),
        )
        _write_json(Path(args.output), result)
        print(
            f"Wrote secondary LLM-judge annotations ({len(result['annotations'])} ok, "
            f"{len(result['errors'])} errors) -> {args.output}"
        )
        for w in result["warnings"]:
            print(f"Warning: {w}", file=sys.stderr)
        return 0

    if args.command == "report":
        exp = load_experiment(args.experiment)
        human = [a for p in (args.human or []) for a in load_annotations(p, exp)]
        judge = [a for p in (args.judge or []) for a in load_annotations(p, exp)]
        data = build_report_data(exp, human=human, judge=judge)
        write_report(data, args.output, args.json_output)
        print(f"Wrote report -> {args.output}" + (f" and {args.json_output}" if args.json_output else ""))
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
