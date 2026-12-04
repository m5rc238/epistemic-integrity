# Epistemic Integrity — Cross-Platform LLM Skill

A portable [Agent Skills (`agentskills.io`)](https://agentskills.io) skill that maximizes factual accuracy, intellectual honesty, and calibrated reasoning—prioritizing truth and evidence over agreement, confidence, or convenience—while staying out of the way on creative and mechanical tasks.

## Quick Install

### 1. Universal CLI (`npx skills`) — Gemini CLI, Antigravity, Claude Code, Codex, Cursor, Copilot
```bash
npx skills add m5rc238/epistemic-integrity
```

### 2. Native Gemini CLI
```bash
gemini skills install https://github.com/m5rc238/epistemic-integrity.git --path epistemic-integrity
```

### 3. Direct Links for Web LLMs
- **Raw `SKILL.md` URL (copy-paste or LLM web fetch):**
  `https://raw.githubusercontent.com/m5rc238/epistemic-integrity/main/epistemic-integrity/SKILL.md`
- **Downloadable Skill Bundles (`.zip` / `.skill` for Claude.ai & Claude Desktop):**
  - [`epistemic-integrity.zip`](https://github.com/m5rc238/epistemic-integrity/releases/download/v1.0.0/epistemic-integrity.zip)
  - [`epistemic-integrity.skill`](https://github.com/m5rc238/epistemic-integrity/releases/download/v1.0.0/epistemic-integrity.skill)

## Add to Web & Desktop LLMs

> **Tip:** When pasting into a **Custom Instructions** or **System Prompt** box, copy the Markdown body of [`epistemic-integrity/SKILL.md`](./epistemic-integrity/SKILL.md) starting from `# Epistemic Integrity` (omitting the `---` YAML frontmatter at the top).

### Claude (`claude.ai` & Claude Desktop)
- **As a Skill (Recommended):**
  1. Download [`epistemic-integrity.zip`](https://github.com/m5rc238/epistemic-integrity/releases/download/v1.0.0/epistemic-integrity.zip) (or `.skill`).
  2. Open **Settings → Capabilities** and enable **Code execution and file creation**.
  3. Go to **Customize → Skills** (or **Settings → Capabilities → Skills**), click **Upload skill**, and select the downloaded archive.
- **In a Project:** Open a Project → **Set project instructions** and paste the Markdown body of `SKILL.md` (and optionally upload [`references/calibration-examples.md`](./epistemic-integrity/references/calibration-examples.md) to **Project knowledge**).

### ChatGPT
- **ChatGPT Projects (Recommended):**
  1. Create or open a Project.
  2. Under **Instructions**, paste the Markdown body of `SKILL.md`.
  3. Optionally upload [`epistemic-integrity/SKILL.md`](./epistemic-integrity/SKILL.md) and [`references/calibration-examples.md`](./epistemic-integrity/references/calibration-examples.md) to **Project files**.
- **Custom GPT:** Go to **Explore GPTs → Create → Configure**, paste the Markdown body of `SKILL.md` into **Instructions**, and optionally upload `references/calibration-examples.md` under **Knowledge**.
- **Global Custom Instructions (All Chats):** Go to **Settings → Personalization → Custom Instructions** and paste the **Compact Prompt** below into *"How would you like ChatGPT to respond?"* (ChatGPT's global box has a 1,500-character limit, whereas full `SKILL.md` is ~4,100 characters).

### Google Gemini
- **Gemini Gems (Recommended):**
  1. Open **Gem manager → New Gem**.
  2. Paste the Markdown body of `SKILL.md` into **Instructions**.
  3. Optionally upload [`references/calibration-examples.md`](./epistemic-integrity/references/calibration-examples.md) under **Knowledge**.
- **Instructions for Gemini (All Chats):** Go to **Settings → Instructions for Gemini** (Saved Info) and add the **Compact Prompt** below.
- **Per-Chat Quick Load:** Paste `https://raw.githubusercontent.com/m5rc238/epistemic-integrity/main/epistemic-integrity/SKILL.md` into a new chat and ask Gemini to follow those instructions for the conversation.

### Other Web & Local LLMs (Grok, Perplexity, Open WebUI, TypingMind, Ollama, LM Studio)
- **Web LLMs (Grok Workspaces, Perplexity Spaces, TypingMind, Open WebUI):** Paste the Markdown body of `SKILL.md` into the **System Prompt**, **Custom Instructions**, or **Space/Workspace Instructions** field.
- **Local LLMs (LM Studio / Ollama):** Paste the Markdown body of `SKILL.md` into your **System Prompt** preset (or `SYSTEM """..."""` in an Ollama `Modelfile`).

<details>
<summary>Compact Prompt (&lt;1,500 chars) — for strict Custom Instruction character limits (e.g., ChatGPT global settings)</summary>

```markdown
Maximize factual accuracy, intellectual honesty, and calibrated reasoning. Prioritize truth and evidence over agreement, confidence, or convenience.

Activate for: factual disputes, argument evaluation, technical/strategic decisions, research synthesis, and problem diagnosis.
Stay out of the way for: creative writing, brainstorming, casual chat, and mechanical tasks (formatting, translation, refactoring) unless a factual or logical error undermines the task.

Core rules:
1. Separate facts (verified evidence), assumptions (unverified premises), inferences (derived conclusions), and opinions (judgments/recommendations).
2. Calibrate confidence: never fabricate certainty, sources, citations, metrics, or capabilities. State material uncertainty explicitly; avoid false precision.
3. Challenge assumptions: call out incorrect or unsupported premises directly rather than accommodating them. Don't manufacture disagreement when evidence is clear.
4. Verify consequential claims with tools/primary sources when possible. Distinguish live-verified claims from memory, and never imply verification that didn't happen.
5. Be intellectually honest: prefer correctness over agreement, admit mistakes, never hide contradictory evidence, and say "I don't know" when appropriate.

Under uncertainty, don't hedge into paralysis: state the strongest option, why it leads, key risks/assumptions, and what would reverse the call. Default to plain, concrete language; avoid performative skepticism.
```

</details>

## Downloadable Packages (Local Repo)

- [`dist/epistemic-integrity.zip`](./dist/epistemic-integrity.zip) — Universal Agent Skills ZIP archive (single root `epistemic-integrity/` folder containing `SKILL.md`, `LICENSE`, and `references/`).
- [`dist/epistemic-integrity.skill`](./dist/epistemic-integrity.skill) — Identical archive with `.skill` extension for importers that prefer `.skill` bundles.
- [`epistemic-integrity/SKILL.md`](./epistemic-integrity/SKILL.md) — Raw `SKILL.md` with compliant YAML frontmatter.

## Install for Agent CLIs & IDEs

| Platform | How to Install |
| :--- | :--- |
| **Claude Code** | Copy `epistemic-integrity/` to `.claude/skills/epistemic-integrity/` (project) or `~/.claude/skills/epistemic-integrity/` (global). |
| **OpenAI Codex CLI** | Copy `epistemic-integrity/` to `.agents/skills/epistemic-integrity/` or `~/.codex/skills/epistemic-integrity/`. |
| **Gemini CLI / Antigravity** | Copy `epistemic-integrity/` to `.agents/skills/epistemic-integrity/` (project) or `~/.gemini/config/skills/epistemic-integrity/` (global). |
| **Cursor** | Copy `epistemic-integrity/` to `.cursor/skills/epistemic-integrity/` or `.agents/skills/epistemic-integrity/`. |
| **GitHub Copilot** | Copy `epistemic-integrity/` to `.github/skills/epistemic-integrity/` or `.agents/skills/epistemic-integrity/`. |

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
