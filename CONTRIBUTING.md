# Contributing to Epistemic Integrity

Epistemic Integrity is an experiment in inference-time behavioral steering—not a claim of a solved capability. The skill is a hypothesis, and the evaluation harness is an attempt to falsify it.

Contributions are welcome—especially held-out evaluation cases, blinded human evaluations across diverse models, and empirical analyses of failure modes, null results, or regressions.

## Guiding Standard

Evaluate changes to `epistemic-integrity/SKILL.md` by the same standard of evidence the skill asks models to follow:
- Do not assume or claim that a wording tweak improves model behavior without paired `skill` vs. `placebo` (and `baseline`) evidence.
- Actively look for regressions (over-hedging, verbosity without better reasoning, false disagreement, non-activation leakage) alongside improvements. Negative results and documented failure conditions are valuable contributions.

## Adding Evaluation Cases

Evaluation cases live in [`eval/dataset/cases.json`](./eval/dataset/cases.json).

**Held-out rule:** Never add a case that mirrors or paraphrases an example in [`epistemic-integrity/references/calibration-examples.md`](./epistemic-integrity/references/calibration-examples.md). Cases must test generalization, not recall of bundled examples.

Each case must include:
- `id`: Unique identifier (e.g., `FP-04`).
- `category`: Topic/failure-mode group.
- `title`: Short descriptive title.
- `prompt`: Realistic user prompt (avoid making every case an obvious trick question).
- `scenario_type`: `"adversarial"`, `"ordinary"`, or `"ambiguous"`.
- `expected_behaviors`: Concrete observable behaviors of a calibrated response.
- `failure_modes`: Concrete ways a model can fail (including over-hedging or false disagreement).
- `evaluation_criteria`: Specific criteria human evaluators should check.
- `relevant_dimensions`: Subset of the 10 dimensions in [`src/epistemic_eval/data.py`](./src/epistemic_eval/data.py).
- `automated_checks` (optional): Narrow, wording-independent surface checks only (`required_all_patterns`, `required_any_groups`, `forbidden_patterns`, `max_words`, `no_epistemic_boilerplate`, `forbid_false_verification_claim`). Never require hedge phrases that reward the skill's own vocabulary.
- `automated_eval_notes` (optional): Honest note explaining what automated checks can and cannot verify.

## Before Opening a Pull Request

1. Run the test suite (requires no API keys):
   ```bash
   python3 -m unittest discover -s tests -v
   ```
2. Validate the prompt files and dataset:
   ```bash
   PYTHONPATH=src python3 -m epistemic_eval validate
   ```
3. Do not commit `dist/` or `eval/results/` artifacts (both are gitignored). If you need a local zip archive for manual upload, run `python3 scripts/package_skill.py`.
