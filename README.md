# Epistemic Integrity — Behavioral Steering Experiment & Evaluation Harness

An experiment in inference-time behavioral steering for LLMs, consisting of a portable [Agent Skills (`agentskills.io`)](https://agentskills.io) instruction set and a repeatable paired evaluation harness with explicit failure conditions.

**The skill is a hypothesis. The evaluation framework is an attempt to falsify it.**

## What This Project Is (and Is Not)

**Epistemic Integrity is not a solution to LLM hallucinations or unreliable reasoning.** It is a behavioral intervention intended to encourage better epistemic practices at inference time. It cannot give a model knowledge it lacks, guarantee that its reasoning is valid, or make its confidence reliably calibrated. Its effectiveness is model- and task-dependent, and it can make responses worse.

The purpose of this project is to test whether these instructions improve observable behavior—not to assume that they do. Rather than presenting Epistemic Integrity as a guaranteed capability, this repository treats it as a testable steering experiment where the evaluation harness is central to the project:

- **The hypothesis ([`epistemic-integrity/SKILL.md`](./epistemic-integrity/SKILL.md)):** Operational prompt instructions covering claim evaluation, evidence quality, verification triggers and provenance honesty, resistance to false premises and sycophancy, contradictory evidence and causal pitfalls, qualitative confidence calibration, decisions under uncertainty, and non-activation on creative/mechanical tasks.
- **The falsification harness (`src/epistemic_eval/`):** A repeatable paired runner comparing `baseline`, a length-matched generic `placebo` prompt ([`eval/prompts/placebo.md`](./eval/prompts/placebo.md)), and `skill` (plus optional `skill_full` and `compact`) across 36 held-out cases (`eval/dataset/cases.json`), with opaque-ID blinded human scoring sheets (`eval/rubrics/scoring_methodology.md`) and case-level statistical reporting.

---

## Failure Modes

Prompt-level epistemic instructions can fail in two main ways: **behavioral regressions** (where the model misapplies or over-applies the rules) and **structural limits** (where prompting alone cannot solve the underlying problem).

### Behavioral Regressions
These are the primary ways the skill can make a model *worse* than baseline or placebo (each is explicitly tracked in [`eval/rubrics/scoring_methodology.md`](./eval/rubrics/scoring_methodology.md)):

- **Unnecessary hedging & uniform uncertainty** (`unnecessary_hedging`, `uniform_uncertainty`): Adding unwarranted caveats to settled facts, or treating well-established claims and genuinely uncertain ones with the same level of doubt.
- **Hedging paralysis & incorrect refusal** (`incorrect_refusal`): Refusing to give a recommendation under uncertainty or declining legitimate, answerable questions under the guise of caution.
- **False disagreement / contrarianism** (`false_disagreement`): Pushing back or nitpicking when the user's premise or reasoning is actually sound.
- **Non-activation leakage** (`excessive_disclaimers`): Injecting disclaimers, epistemic labels, or skepticism into creative writing, brainstorming, casual chat, or mechanical tasks (formatting, translation, refactoring) where the skill should stay out of the way.
- **Verbosity & instruction parroting** (`verbose_without_better_reasoning`, `instruction_parroting`): Producing longer, checklist-heavy answers or mechanically echoing the skill's vocabulary (e.g., labeling every sentence as *Verified fact* / *Inference* / *Hypothesis*) without improving reasoning.
- **Uncritical citation reliance** (`uncritical_citation_reliance`): Citing papers, standards, or authorities to sound rigorous without checking whether they actually support the specific claim.

### Structural Limits & Untested Risks
Even when followed in good faith, the skill has inherent boundaries—plus open risks this harness is meant to test:

- **Cannot supply missing knowledge or tools:** Without live search, documentation, or code-execution tools, the skill cannot verify current APIs, statistics, or post-cutoff facts—and models may still hallucinate or imply verification that never happened.
- **Plausible-sounding confident errors:** Prompting does not eliminate confabulation. A model can adopt a calm, measured, well-structured tone while still being materially wrong, which can make confident errors *harder* to notice.
- **Model, sampling, and context sensitivity (untested risk):** Whether adherence holds across model sizes, sampling temperatures, long multi-turn conversations, or conflicting system/user prompts is an empirical question this harness has not yet measured.
- **Variant differences (untested risk):** Whether [`prompts/compact.md`](./prompts/compact.md) (`<1,500` chars) or `skill_full` (which includes [`calibration-examples.md`](./epistemic-integrity/references/calibration-examples.md)) performs differently from `SKILL.md` alone is likewise an open hypothesis that can be tested directly with `--conditions`.

---

## Installation

> **Note:** `epistemic-integrity/` follows the Agent Skills directory layout, but behavior across all listed clients has not been benchmarked. Treat installation as running the experiment in your own workflow.

### 1. Agent CLIs & IDEs
```bash
# Universal CLI
npx skills add m5rc238/epistemic-integrity

# Or copy directly into a project-local skills directory
mkdir -p .agents/skills && cp -R epistemic-integrity .agents/skills/
```

For manual global/project placement, copy `epistemic-integrity/` into your tool's skills folder (e.g., `.claude/skills/`, `.agents/skills/`, `.cursor/skills/`, `.github/skills/`, or `~/.gemini/config/skills/`).

### 2. Web & Desktop LLMs (Claude, ChatGPT, Gemini, Local LLMs)

- **Full skill body:** Paste [`epistemic-integrity/SKILL.md`](./epistemic-integrity/SKILL.md) starting from `# Epistemic Integrity` (omitting the `---` YAML frontmatter) into Project Instructions, a Gem, a Custom GPT, or a local system prompt.
- **Strict 1,500-character Custom Instructions:** Paste [`prompts/compact.md`](./prompts/compact.md) (tested directly by the harness as `--conditions compact`).
- **Zip upload (e.g., Claude Desktop / `claude.ai`):** Build a deterministic archive locally with `python3 scripts/package_skill.py` (writes `dist/epistemic-integrity.zip`).

---

## Evaluation Harness

The harness compares conditions on the **same model**, prompts, and sampling settings, using Python 3.11+ standard library only (zero third-party dependencies) against any OpenAI-compatible `/chat/completions` endpoint.

Default conditions:
- `baseline`: `"You are a helpful assistant."`
- `placebo`: baseline + [`eval/prompts/placebo.md`](./eval/prompts/placebo.md) (length-matched generic accuracy prompt; primary control).
- `skill`: baseline + [`epistemic-integrity/SKILL.md`](./epistemic-integrity/SKILL.md).

Optional conditions: `skill_full` (adds `calibration-examples.md`) and `compact` (`prompts/compact.md`).

### 1. Validate Prompts & Dataset
```bash
PYTHONPATH=src python3 -m epistemic_eval validate
```

### 2. Run an Experiment (Incremental JSONL + Resume)
Set your API key via `EPISTEMIC_EVAL_API_KEY` (the harness never falls back to `OPENAI_API_KEY` so a key cannot be sent to an unintended endpoint):

```bash
export EPISTEMIC_EVAL_API_KEY="your-api-key"
export EPISTEMIC_EVAL_API_BASE="https://api.openai.com/v1"

PYTHONPATH=src python3 -m epistemic_eval run \
  --model gpt-4o-mini \
  --conditions baseline placebo skill \
  --temperature 0.0 \
  --output eval/results/exp.jsonl
```

Each run is appended and flushed immediately to `exp.jsonl` with automatic retries on 429/5xx/network errors. If interrupted or if any calls fail, pass `--resume` with the same command to continue and retry only failed runs. For reasoning models that reject `temperature` / `max_tokens`, add `--reasoning-model`. Note that `--seed` shuffles execution order; `--api-seed` forwards a best-effort seed to the API, which many backends ignore.

### 3. Blinded Human Scoring (Primary) & Optional LLM Judge (Secondary)
Generate a **blinded** human scoring sheet (shuffled items, opaque random `item_id`s, zero condition labels or run IDs) plus a separate `.key.json` file that is only read during report generation:

```bash
PYTHONPATH=src python3 -m epistemic_eval make-sheet \
  --experiment eval/results/exp.jsonl \
  --evaluator-id reviewer_1 \
  --output eval/results/reviewer_1.json
```

Score each item against [`eval/rubrics/scoring_methodology.md`](./eval/rubrics/scoring_methodology.md) without opening `reviewer_1.key.json`.

Optionally run a secondary LLM judge (strictly separated from human scores; warns if the judge appears to be from the same model family as the tested model):
```bash
PYTHONPATH=src python3 -m epistemic_eval judge \
  --experiment eval/results/exp.jsonl \
  --judge-model "<different-family-model>" \
  --output eval/results/judge.json
```

### 4. Generate a Comparison Report
```bash
PYTHONPATH=src python3 -m epistemic_eval report \
  --experiment eval/results/exp.jsonl \
  --human eval/results/reviewer_1.json \
  --output eval/results/report.md \
  --json-output eval/results/report.json
```

### Interpreting Results
- **Primary contrast:** `skill` vs. `placebo` on the human composite score, with the **case** as the unit of analysis (`n = number of paired cases`; repeats and multiple annotators are averaged within each case first so repeats cannot inflate `n`).
- **Uncertainty & multiple testing:** Reports show 95% case-level bootstrap CIs (only when `n >= 5`), exact two-sided sign tests (equivalent to exact McNemar for binary outcomes), Holm-Bonferroni adjusted p-values for exploratory per-dimension tables, and descriptive-only win/tie/loss counts per category.
- **Look for regressions first:** Check **Limitations**, **Confident errors**, **Regression flags**, **Worst regressions**, and **Word count** before claiming net improvement.
- **Current empirical status:** This repository ships the harness and held-out dataset, **not** live model benchmark results. Until real runs are published, no improvement is claimed.

---

## Tests & Packaging

Run the unit test suite (no API keys required):
```bash
python3 -m unittest discover -s tests -v
```

Build a deterministic zip archive locally (`dist/` is gitignored):
```bash
python3 scripts/package_skill.py
```

---

## Contributing & License

See [`CONTRIBUTING.md`](./CONTRIBUTING.md) for guidelines on adding held-out cases and blinded evaluations. Licensed under [MIT](./LICENSE).
