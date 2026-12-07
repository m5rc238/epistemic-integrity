"""Run every (case, repeat, condition) and append each result to a JSONL file as it completes."""

from __future__ import annotations

import json
import random
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from epistemic_eval.checks import run_automated_checks
from epistemic_eval.data import EvalCase, sha256_text
from epistemic_eval.provider import Provider


@dataclass
class Run:
    run_id: str
    case_id: str
    category: str
    condition: str
    repeat_index: int
    execution_order: int
    response_text: str | None
    error: str | None = None
    word_count: int = 0
    latency_ms: float = 0.0
    finish_reason: str | None = None
    usage: dict[str, Any] = field(default_factory=dict)
    timestamp_utc: str = ""
    automated_check: dict[str, Any] | None = None

    @property
    def ok(self) -> bool:
        return self.error is None and self.response_text is not None


@dataclass
class Experiment:
    header: dict[str, Any]
    runs: dict[str, Run]  # run_id -> latest record (a success wins over a failure)

    @property
    def conditions(self) -> list[str]:
        return list(self.header["config"]["conditions"])


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_schedule(
    cases: list[EvalCase], conditions: list[str], *, repeats: int, seed: int, randomize: bool = True
) -> list[tuple[EvalCase, int, str]]:
    tasks = [(c, r, cond) for r in range(repeats) for c in cases for cond in conditions]
    if randomize:
        random.Random(seed).shuffle(tasks)
    return tasks


def load_experiment(path: str | Path) -> Experiment:
    target = Path(path)
    if not target.exists():
        raise FileNotFoundError(f"Experiment file not found: {target}")
    header: dict[str, Any] | None = None
    runs: dict[str, Run] = {}
    for line in target.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        obj = json.loads(line)
        kind = obj.pop("type", None)
        if kind == "header":
            header = obj
        elif kind == "run":
            run = Run(**obj)
            prev = runs.get(run.run_id)
            if prev is None or run.ok or not prev.ok:
                runs[run.run_id] = run
    if header is None:
        raise ValueError(f"{target} has no header line; is it an experiment file?")
    return Experiment(header=header, runs=runs)


def run_experiment(
    *,
    cases: list[EvalCase],
    dataset_sha256: str,
    system_prompts: dict[str, str],
    provider: Any,
    config: dict[str, Any],
    output_path: str | Path,
    resume: bool = False,
    log: Callable[[str], None] = lambda _msg: None,
) -> Experiment:
    """Execute the schedule, writing a header line then one JSON line per run.

    `config` keys: model, temperature, max_tokens, repeats, seed, randomize, timeout,
    api_seed (None to omit). Conditions are the keys of `system_prompts`.
    """
    out = Path(output_path)
    conditions = list(system_prompts)
    header = {
        "experiment_id": f"exp_{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}_{uuid.uuid4().hex[:6]}",
        "created_utc": _now(),
        "config": {**config, "conditions": conditions},
        "dataset_sha256": dataset_sha256,
        "prompt_sha256": {c: sha256_text(p) for c, p in system_prompts.items()},
        "case_ids": [c.id for c in cases],
    }

    done: set[str] = set()
    if out.exists():
        if not resume:
            raise FileExistsError(f"{out} exists; pass --resume to continue it or choose a new path.")
        existing = load_experiment(out)
        for key in ("dataset_sha256", "prompt_sha256", "case_ids"):
            if existing.header.get(key) != header[key]:
                raise ValueError(f"Cannot resume {out}: {key} differs from the original run.")
        for key in ("model", "temperature", "max_tokens", "repeats", "conditions"):
            if existing.header["config"].get(key) != header["config"].get(key):
                raise ValueError(f"Cannot resume {out}: config {key!r} differs from the original run.")
        header = existing.header
        done = {rid for rid, r in existing.runs.items() if r.ok}
    else:
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", encoding="utf-8") as fh:
            fh.write(json.dumps({"type": "header", **header}, ensure_ascii=False) + "\n")

    cfg = header["config"]
    schedule = build_schedule(
        cases, conditions, repeats=cfg["repeats"], seed=cfg["seed"], randomize=cfg["randomize"]
    )
    with out.open("a", encoding="utf-8") as fh:
        for order, (case, rep, cond) in enumerate(schedule):
            run_id = f"{case.id}__r{rep}__{cond}"
            if run_id in done:
                continue
            run = Run(
                run_id=run_id,
                case_id=case.id,
                category=case.category,
                condition=cond,
                repeat_index=rep,
                execution_order=order,
                response_text=None,
                timestamp_utc=_now(),
            )
            try:
                res = provider.complete(
                    [{"role": "system", "content": system_prompts[cond]}, {"role": "user", "content": case.prompt}],
                    model=cfg["model"],
                    temperature=cfg["temperature"],
                    max_tokens=cfg["max_tokens"],
                    seed=cfg.get("api_seed"),
                    timeout=cfg["timeout"],
                )
                run.response_text = res.content
                run.word_count = len(res.content.split())
                run.latency_ms = res.latency_ms
                run.finish_reason = res.finish_reason
                run.usage = res.usage
                run.automated_check = run_automated_checks(case, res.content)
            except Exception as exc:  # recorded; retried on --resume
                run.error = f"{type(exc).__name__}: {exc}"
            fh.write(json.dumps({"type": "run", **asdict(run)}, ensure_ascii=False) + "\n")
            fh.flush()
            log(f"[{order + 1}/{len(schedule)}] {run_id}: {'ok' if run.ok else run.error}")

    return load_experiment(out)
