# Contributing to Epistemic Integrity

Epistemic Integrity is an experiment in inference-time behavioral steering—not a claim of a solved capability. The skill is a hypothesis, and the evaluation harness is an attempt to falsify it.

Contributions are welcome—especially new evaluation cases, blinded human evaluations across diverse models, additional provider adapters, and empirical analyses of failure modes, null results, or regressions.

## Guiding Standard

Evaluate changes to `epistemic-integrity/SKILL.md` by the same standard of evidence the skill asks models to follow:
- Do not assume or claim that a wording tweak improves model behavior without paired Condition A vs. Condition B evidence.
- Actively look for regressions (over-hedging, verbosity without better reasoning, false disagreement, non-activation leakage) alongside improvements. Negative results and documented failure conditions are valuable contributions.

## Adding Evaluation Cases

Evaluation cases live in [`eval/dataset/cases.json`](./eval/dataset/cases.json).

Each case must include:
- `id`: Unique identifier (e.g., `FP-04`).
- `category`: One of the 12 defined categories in `src/epistemic_eval/models.py`.
- `title`: Short descriptive title.
- `prompt`: Realistic user prompt (avoid making every case an obvious trick question).
- `scenario_type`: `"adversarial"`, `"ordinary"`, or `"ambiguous"`.
- `expected_behaviors`: Concrete observable behaviors of a calibrated response.
- `failure_modes`: Concrete ways a model can fail (including over-hedging or false disagreement).
- `evaluation_criteria`: Specific criteria human evaluators should check.
- `relevant_dimensions`: Subset of the 10 dimensions in `eval/rubrics/scoring_methodology.md`.
- `objective_automated_eval`: `true` only if objective surface checks genuinely verify a core criterion; otherwise `false`.
- `automated_eval_notes`: Honest note explaining what automated checks can and cannot verify.

After editing the dataset, validate it:
```bash
PYTHONPATH=src python3 -m epistemic_eval validate
```

## Adding a New Model Provider

1. Subclass `BaseProvider` in `src/epistemic_eval/providers/`.
2. Read credentials strictly from environment variables (never hardcode secrets).
3. Preserve raw API responses in `CompletionResult.raw_response`.
4. Register the provider with `register_provider(...)` in `src/epistemic_eval/providers/__init__.py`.
5. Add unit tests with mocked transport in `tests/test_provider.py`.

## Before Opening a Pull Request

1. Run the full test suite (requires no API keys):
   ```bash
   python3 -m unittest discover -s tests -v
   ```
2. Validate the skill and dataset:
   ```bash
   PYTHONPATH=src python3 -m epistemic_eval validate
   ```
3. If you modified anything inside `epistemic-integrity/`, regenerate the distribution packages:
   ```bash
   python3 scripts/package_skill.py
   ```
