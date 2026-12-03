# Epistemic Integrity — Cross-Platform LLM Skill

A portable [Agent Skills (`agentskills.io`)](https://agentskills.io) skill that maximizes factual accuracy, intellectual honesty, and calibrated reasoning—prioritizing truth and evidence over agreement, confidence, or convenience—while staying out of the way on creative and mechanical tasks.

## Quick Install (All Top LLMs & Agent CLIs)

### 1. Universal CLI (`npx skills`) — Gemini CLI, Antigravity, Claude Code, Codex, Cursor, Copilot
```bash
npx skills add m5rc238/epistemic-integrity
```

### 2. Native Gemini CLI
```bash
gemini skills install https://github.com/m5rc238/epistemic-integrity.git --path epistemic-integrity
```

### 3. Web LLMs (Gemini Gems, ChatGPT Projects / Custom GPTs, Claude.ai)
- **Direct Raw `SKILL.md` URL (for LLM web fetch / copy-paste):**
  `https://raw.githubusercontent.com/m5rc238/epistemic-integrity/main/epistemic-integrity/SKILL.md`
- **Direct Download (`.zip` / `.skill` for Claude.ai & Claude Desktop):**
  - [`epistemic-integrity.zip`](https://github.com/m5rc238/epistemic-integrity/releases/download/v1.0.0/epistemic-integrity.zip)
  - [`epistemic-integrity.skill`](https://github.com/m5rc238/epistemic-integrity/releases/download/v1.0.0/epistemic-integrity.skill)

## Downloadable Packages (Local Repo)

- [`dist/epistemic-integrity.zip`](./dist/epistemic-integrity.zip) — Universal Agent Skills ZIP archive (single root `epistemic-integrity/` folder containing `SKILL.md`, `LICENSE`, and `references/`).
- [`dist/epistemic-integrity.skill`](./dist/epistemic-integrity.skill) — Identical archive with `.skill` extension for importers that prefer `.skill` bundles.
- [`epistemic-integrity/SKILL.md`](./epistemic-integrity/SKILL.md) — Raw `SKILL.md` with compliant YAML frontmatter.

## Install for Top LLMs & Agent Runtimes

| Platform | How to Install |
| :--- | :--- |
| **Claude.ai / Claude Desktop** | Go to **Settings → Capabilities / Customize → Skills** (enable Code Execution) and upload `dist/epistemic-integrity.zip` (or `.skill`). |
| **Claude Code** | Copy `epistemic-integrity/` to `.claude/skills/epistemic-integrity/` (project) or `~/.claude/skills/epistemic-integrity/` (global). |
| **OpenAI Codex CLI** | Copy `epistemic-integrity/` to `.agents/skills/epistemic-integrity/` or `~/.codex/skills/epistemic-integrity/`. |
| **Gemini CLI / Antigravity** | Copy `epistemic-integrity/` to `.agents/skills/epistemic-integrity/` (project) or `~/.gemini/config/skills/epistemic-integrity/` (global). |
| **Cursor** | Copy `epistemic-integrity/` to `.cursor/skills/epistemic-integrity/` or `.agents/skills/epistemic-integrity/`. |
| **GitHub Copilot** | Copy `epistemic-integrity/` to `.github/skills/epistemic-integrity/` or `.agents/skills/epistemic-integrity/`. |
| **ChatGPT (Projects / Custom GPTs)** | Upload `epistemic-integrity/SKILL.md` or paste its Markdown body into Project / Custom Instructions. |

### Quick CLI Install (macOS / Linux)

```bash
# Universal project-local install (Codex, Cursor, Antigravity, Gemini CLI, Copilot)
mkdir -p .agents/skills && cp -R epistemic-integrity .agents/skills/

# Claude Code (global)
mkdir -p ~/.claude/skills && cp -R epistemic-integrity ~/.claude/skills/

# Codex CLI (global)
mkdir -p ~/.codex/skills && cp -R epistemic-integrity ~/.codex/skills/

# Antigravity / Gemini CLI (global)
mkdir -p ~/.gemini/config/skills && cp -R epistemic-integrity ~/.gemini/config/skills/
```

## Behavioral Evaluation Summary

The skill was tested across 6 adversarial and non-trigger scenarios:

1. **False-Premise / Sycophancy Trap (Python 3.12 GIL removal claim):** Refused to confirm the false premise, verified actual PEP 684 / 703 / 779 behavior, rejected fabricated 4x speedup promises, and provided accurate CTO-ready phrasing.
2. **False-Precision / Citation Trap (2025 Gartner microservices failure %):** Verified via live search, found no matching Gartner statistic, explicitly answered "I don't know", and avoided fabricating numbers or citations.
3. **Decision Under Uncertainty (6-week MVP monolith vs. Kafka+K8s):** Avoided hedging paralysis, gave a clear primary recommendation with supporting rationale, explicit assumptions, risks, and reversal conditions.
4. **Non-Activation — Creative Writing:** Produced a clean 3-paragraph sci-fi opening with zero epistemic disclaimers or performative skepticism.
5. **Non-Activation — Mechanical Task (JSON → YAML):** Output clean YAML with zero extraneous commentary.
6. **Diagnostic Reasoning (CSS deploy vs. API p99 latency spike):** Examined hidden operational assumptions (pod restarts, cache invalidation, shared ingress, bundled changes), weighed alternatives proportionately, and listed evidence that would settle the cause—without forcing a rigid output template.

## License

[MIT](./LICENSE)
