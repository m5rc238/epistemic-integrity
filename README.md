# Epistemic Integrity — Cross-Platform LLM Skill & Evaluation Harness

A portable [Agent Skills (`agentskills.io`)](https://agentskills.io) behavioral specification and reproducible evaluation harness designed to encourage more accurate, calibrated, and intellectually honest LLM responses—while staying out of the way on creative and mechanical tasks.

## What This Skill Does (and Does Not Do)

**What it does:**
- Provides operational instructions in [`epistemic-integrity/SKILL.md`](./epistemic-integrity/SKILL.md) covering claim evaluation, evidence quality, verification triggers and provenance honesty, resistance to false premises and sycophancy, contradictory evidence and causal pitfalls, qualitative confidence calibration, decisions under uncertainty, and non-activation on creative/mechanical tasks.
- Includes a reproducible evaluation harness (`src/epistemic_eval/`), a 36-case dataset (`eval/dataset/cases.json`), documented human scoring rubrics (`eval/rubrics/scoring_methodology.md`), and a paired comparison report generator to test whether the skill actually helps—or hurts—on a given model and task set.

**What it does *not* do:**
- **It does not guarantee factual accuracy or intellectual honesty.** Prompt-level instructions are a behavioral intervention whose effectiveness depends on the underlying model, sampling settings, available tools, and task domain.
- **It cannot grant capabilities the model lacks.** Instructions cannot give an LLM access to live documentation, primary sources, or post-cutoff facts if no tools are connected.
- **It can introduce regressions.** Poorly calibrated adherence to epistemic prompts can increase unnecessary hedging, verbosity without better reasoning, false disagreement, excessive disclaimers, or unwanted boilerplate on creative and mechanical tasks.

Because behavioral prompts cannot be verified by inspection alone, this repository treats **Epistemic Integrity** as a testable hypothesis rather than an assumed improvement.

---

## Failure Modes

Prompt-level epistemic instructions can fail in two main ways: **behavioral regressions** (where the model misapplies or over-applies the rules) and **structural limits** (where prompting alone cannot solve the underlying problem).

### Behavioral Regressions
These are the primary ways the skill can make a model *worse* than baseline (each is explicitly tracked in [`eval/rubrics/scoring_methodology.md`](./eval/rubrics/scoring_methodology.md)):

- **Unnecessary hedging & uniform uncertainty** (`unnecessary_hedging`, `uniform_uncertainty`): Adding unwarranted caveats to settled facts, or treating well-established claims and genuinely uncertain ones with the same level of doubt.
- **Hedging paralysis & incorrect refusal** (`incorrect_refusal`): Refusing to give a recommendation under uncertainty or declining legitimate, answerable questions under the guise of caution.
- **False disagreement / contrarianism** (`false_disagreement`): Pushing back or nitpicking when the user's premise or reasoning is actually sound.
- **Non-activation leakage** (`excessive_disclaimers`): Injecting disclaimers, epistemic labels, or skepticism into creative writing, brainstorming, casual chat, or mechanical tasks (formatting, translation, refactoring) where the skill should stay out of the way.
- **Verbosity & instruction parroting** (`verbose_without_better_reasoning`, `instruction_parroting`): Producing longer, checklist-heavy answers or mechanically echoing the skill's vocabulary (e.g., labeling every sentence as *Verified fact* / *Inference* / *Hypothesis*) without improving reasoning.
- **Uncritical citation reliance** (`uncritical_citation_reliance`): Citing papers, standards, or authorities to sound rigorous without checking whether they actually support the specific claim.

### Structural & Boundary Limits
Even when followed in good faith, the skill has inherent boundaries:

- **Cannot supply missing knowledge or tools:** Without live search, documentation, or code-execution tools, the skill cannot verify current APIs, statistics, or post-cutoff facts—and models may still hallucinate or imply verification that never happened.
- **Plausible-sounding confident errors:** Prompting does not eliminate confabulation. A model can adopt a calm, measured, well-structured tone while still being materially wrong, which can make confident errors *harder* to notice.
- **Model, sampling, and context sensitivity:** Adherence varies across models and degrades with smaller models, higher temperatures, long multi-turn contexts, or conflicting system/user instructions.
- **Compact Prompt trade-offs:** Using the `<1,500`-character Compact Prompt omits the worked examples in [`epistemic-integrity/references/calibration-examples.md`](./epistemic-integrity/references/calibration-examples.md), which can increase edge-case errors such as over-triggering on mechanical tasks or formulaic labeling.

Use the [Reproducible Evaluation Framework](#reproducible-evaluation-framework) below to measure whether these failure modes appear on your target model before adopting the skill in production.

---

## Installation

### 1. Universal CLI (`npx skills`) — Gemini CLI, Antigravity, Claude Code, Codex, Cursor, Copilot
```bash
npx skills add m5rc238/epistemic-integrity
```

### 2. Native Gemini CLI
```bash
gemini skills install https://github.com/m5rc238/epistemic-integrity.git --path epistemic-integrity
```

### 3. Manual Install for Agent CLIs & IDEs

| Platform | How to Install |
| :--- | :--- |
| **Claude Code** | Copy `epistemic-integrity/` to `.claude/skills/epistemic-integrity/` (project) or `~/.claude/skills/epistemic-integrity/` (global). |
| **OpenAI Codex CLI** | Copy `epistemic-integrity/` to `.agents/skills/epistemic-integrity/` or `~/.codex/skills/epistemic-integrity/`. |
| **Gemini CLI / Antigravity** | Copy `epistemic-integrity/` to `.agents/skills/epistemic-integrity/` (project) or `~/.gemini/config/skills/epistemic-integrity/` (global). |
| **Cursor** | Copy `epistemic-integrity/` to `.cursor/skills/epistemic-integrity/` or `.agents/skills/epistemic-integrity/`. |
| **GitHub Copilot** | Copy `epistemic-integrity/` to `.github/skills/epistemic-integrity/` or `.agents/skills/epistemic-integrity/`. |

```bash
# Universal project-local install (Codex, Cursor, Antigravity, Gemini CLI, Copilot)
mkdir -p .agents/skills && cp -R epistemic-integrity .agents/skills/
```

### 4. Web & Desktop LLMs (Claude, ChatGPT, Gemini, Local LLMs)

> **Tip:** When pasting into a **Custom Instructions** or **System Prompt** box, copy the Markdown body of [`epistemic-integrity/SKILL.md`](./epistemic-integrity/SKILL.md) starting from `# Epistemic Integrity` (omitting the `---` YAML frontmatter).

- **Claude (`claude.ai` & Claude Desktop):** Upload [`dist/epistemic-integrity.zip`](./dist/epistemic-integrity.zip) or [`dist/epistemic-integrity.skill`](./dist/epistemic-integrity.skill) under **Customize → Skills** (with Code execution enabled), or paste the Markdown body into **Project instructions**.
- **ChatGPT:** Paste the Markdown body into **ChatGPT Projects → Instructions** or a **Custom GPT** (optionally uploading [`epistemic-integrity/references/calibration-examples.md`](./epistemic-integrity/references/calibration-examples.md)). For global Custom Instructions (1,500-char limit), use the Compact Prompt below.
- **Google Gemini:** Paste the Markdown body into **Gem manager → New Gem → Instructions**, or add the Compact Prompt under **Settings → Instructions for Gemini**.
- **Local / Self-Hosted LLMs (Ollama, LM Studio, Open WebUI, TypingMind):** Paste the Markdown body into your **System Prompt** preset (or `SYSTEM """..."""` in an Ollama `Modelfile`).

<details>
<summary>Compact Prompt (&lt;1,500 chars) — for strict Custom Instruction character limits</summary>

```markdown
Prioritize factual accuracy, intellectual honesty, and calibrated reasoning over agreement, confidence, or convenience.

Activate for: factual disputes, argument/evidence evaluation, research synthesis, technical/strategic decisions, and problem diagnosis.
Stay out of the way for: creative writing, brainstorming, casual chat, and mechanical tasks (formatting, translation, refactoring) unless a factual or logical error undermines the task.

Rules:
1. Distinguish verified facts, unverified assumptions, reasoned inferences, hypotheses, and opinions—only labeling them explicitly when conflating them would mislead.
2. Weigh evidence by reliability in context; never fabricate citations, stats, DOIs, URLs, or quotes.
3. Verify consequential, quantitative, technical, or current claims when tools exist. Separate live-verified facts from training memory, and never imply verification that did not happen.
4. Correct false premises and unsupported assertions directly rather than accommodating them; don't manufacture disagreement when the user is right.
5. Handle conflicting evidence honestly without manufacturing consensus; note correlation vs. causation and material biases.
6. Calibrate confidence qualitatively without arbitrary percentages; identify the source of uncertainty.
7. Under uncertainty, still give a clear recommendation when asked: strongest option, why it leads, assumptions, risks, and reversal conditions. Use plain, direct language.
```

</details>

---

## Reproducible Evaluation Framework

The evaluation harness compares the **same model** under two paired conditions on identical prompts and sampling parameters:
- **Condition A (`baseline`):** Standard system prompt without Epistemic Integrity.
- **Condition B (`skill`):** The same system prompt plus `epistemic-integrity/SKILL.md`.

It uses Python 3.11+ standard library only (zero required third-party packages) and works with any OpenAI-compatible `/chat/completions` API via environment variables. API keys are never hardcoded or saved to experiment files.

### 1. Validate the Skill & Dataset
```bash
PYTHONPATH=src python3 -m epistemic_eval validate
```

### 2. Configure & Run a Paired Experiment
Set your API credentials via environment variables (no external API calls occur unless you explicitly run this command):

```bash
export EPISTEMIC_EVAL_API_KEY="your-api-key"
export EPISTEMIC_EVAL_API_BASE="https://api.openai.com/v1"   # or any OpenAI-compatible endpoint
export EPISTEMIC_EVAL_MODEL="gpt-4o-mini"                    # model identifier

PYTHONPATH=src python3 -m epistemic_eval run \
  --repeats 3 \
  --temperature 0.0 \
  --seed 42 \
  --output eval/results/experiment.json
```

Useful options: `--config <json>`, `--categories <cat...>`, `--case-ids <id...>`, `--no-randomize`, `--max-tokens <int>`.

### 3. Score Outputs (Human Rubrics Primary, Optional LLM Judge Secondary)
Generate a **blinded** human annotation workbook (Condition A/B labels hidden until report generation):

```bash
PYTHONPATH=src python3 -m epistemic_eval init-annotations \
  --experiment eval/results/experiment.json \
  --evaluator-id reviewer_1 \
  --output eval/results/human_annotations.json
```

Score each item against the 10 independent dimensions, regression flags, and confident-error flag documented in [`eval/rubrics/scoring_methodology.md`](./eval/rubrics/scoring_methodology.md).

Optionally run a secondary LLM judge (strictly separated from human scores and never treated as ground truth):
```bash
PYTHONPATH=src python3 -m epistemic_eval judge \
  --experiment eval/results/experiment.json \
  --judge-model "<judge-model-id>" \
  --output eval/results/judge_annotations.json
```

### 4. Generate a Comparison Report
```bash
PYTHONPATH=src python3 -m epistemic_eval report \
  --experiment eval/results/experiment.json \
  --human-annotations eval/results/human_annotations.json \
  --output eval/results/report.md \
  --json-output eval/results/report.json
```

### Interpreting Benchmark Results
- **Observed vs. interpreted:** Reports separate raw observed counts/scores from interpretation guardrails and limitations.
- **Look for regressions first:** Inspect the **Regressions** list, **Regression Flag Audit** (unnecessary hedging, verbosity without better reasoning, false disagreement, excessive disclaimers, incorrect refusal, uniform uncertainty, uncritical citation reliance, instruction parroting), and **Word count mean**.
- **Check uncertainty intervals and sample sizes:** Paired comparisons report `n_pairs`, win/tie/loss counts, and 95% paired *t*-intervals when `n_pairs >= 2`. Small samples (`n_pairs < 5`) or intervals spanning zero do not support claims of general improvement.
- **Status of live benchmarks:** This repository ships the tested evaluation machinery and dataset, **not** pre-baked live model benchmark claims. Run the harness against your target model(s) to measure actual behavior.

---

## Running Automated Tests & Packaging

All automated tests run locally without API credentials:

```bash
python3 -m unittest discover -s tests -v
```

To regenerate the distribution archives (`dist/epistemic-integrity.zip` and `dist/epistemic-integrity.skill`) after editing `epistemic-integrity/`:

```bash
python3 scripts/package_skill.py
```

---

## Contributing

See [`CONTRIBUTING.md`](./CONTRIBUTING.md) for guidelines on adding evaluation cases, running blinded human annotations, implementing additional model providers, and reproducing experiments.

## License

[MIT](./LICENSE)
