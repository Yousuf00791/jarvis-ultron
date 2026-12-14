# Design — Jarvis+Ultron modes scaffold

## Intent
A personal, runnable starting point for a Jarvis+Ultron assistant that the
owner modifies progressively, rather than a fork of someone else's large repo.

## Approaches considered
1. **Fork/clone OpenUltron wholesale** — fastest to a full voice assistant, but
   heavy (uv extras, Node 22 HUD, OmniRoute, Rust crates), Windows-orb-centric,
   and hard to learn/customise. Rejected as the *starting* point; kept as the
   reference implementation and upgrade path.
2. **Clean-room scaffold (chosen)** — stdlib-only Python core implementing the
   same architecture (wake/mode → router → brain → TTS → memory, HUD orb),
   with mock/Ollama/OpenRouter brains and text/voice extension points.
   Runs anywhere with zero keys; each heavy feature (Whisper mic loop, Kokoro,
   PC control, MCP, OpenJarvis) slots into a marked seam.
3. **Single-mode Jarvis clone** — simpler, but loses the actual ask: switchable
   JARVIS/FRIDAY/ULTRON personas in one assistant.

## Goals
- Three modes differing in persona prompt, greeting, voice rate, HUD colour.
- Instant local router for time/date/calc/memory/mode-switch (no model call).
- SQLite memory (facts + log) injected into brain context.
- Zero-dependency default run; optional voice extra (pyttsx3).
- Tested core (`unittest`, no network/mic/keys needed).

## Non-goals (v0.1)
Real mic STT, neural TTS, launching apps/controlling the PC, MCP servers,
cloud sync, packaging installers.

## Roadmap
1. Mic loop: faster-whisper + energy VAD — **done** (`listen.py`, `--listen`);
   remaining: streaming partials + barge-in interruption during TTS.
2. TTS quality: Kokoro local (per-persona pitch: Ultron pitched-down + echo).
3. Tools behind approval gate: open apps/files, browser (Playwright), Gmail/Calendar.
4. MCP client as the tool layer (isair/OpenJarvis pattern).
5. Optional: run on top of Stanford OpenJarvis (`open-jarvis/OpenJarvis`) for
   agents/presets/evals, keeping this persona/HUD layer.

## Safety
Approval-gated stubs only; AST calculator (no `eval`); loopback-only HUD;
keys via environment; no telemetry.
