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
1. Mic loop: faster-whisper + energy VAD — **done** (`listen.py`, `--listen`),
   plus barge-in sentence interruption (`--barge-in`); remaining: streaming partials.
2. Wake-word detector: openWakeWord ONNX (`--wake openwakeword`, hey_jarvis model
   for all personas) + Porcupine option — **done**. Custom per-phrase models
   (`--wake custom`): logistic head on openWakeWord embeddings trained synthetically
   with Piper voices (`scripts/train_wake.py`); shipped `ultron.npz`/`friday.npz`
   pass live spot checks (7/7, 6/6) but clip-level precision on held-out-rate
   negatives is weak (~0.5) — synth-only models, retrain with real mic samples
   (`scripts/collect_wake_samples.py`) before relying on them.
3. TTS quality: Kokoro per-persona voices (`--tts kokoro`, heavy torch extra) — **done**
   (code path; not installed by default). Remaining: Ultron pitch-down/echo polish.
4. Tools behind approval gate — **done**: open apps/URLs, clipboard, media keys, system
   info, weather/web search (keyless), Playwright fetch, screenshots + Ollama vision,
   reminders/timers, morning brief, deep research, Gmail/Calendar (OAuth script),
   Android ADB, MCP stdio client, Telegram bot. Persona-tiered gating (JARVIS asks,
   FRIDAY fast-but-safe, ULTRON autonomous with `--allow-actions`).
5. Memory: FTS5 + triples + semantic embeddings (hash default, Ollama nomic-embed-text
   with automatic re-index on model change) — **done**.
6. Packaging: one-file PyInstaller exe (`scripts/build.ps1`), trimmed 226→143 MB by
   excluding scipy/sklearn/torch/wake/playwright modules — **done**; remaining: installer/signing.
7. Presets + optional OpenJarvis delegation, scheduled jobs/monitor, HUD chat/webhook,
   file/shell tools, Piper TTS, streaming partials, custom wake-model paths, Telegram
   voice replies — **done**.
7. Cosmetic HUD redesign — **deferred** (functional orb shipped).
8. Optional: run on top of Stanford OpenJarvis (`open-jarvis/OpenJarvis`) for
   agents/presets/evals, keeping this persona/HUD layer.

## Safety
Approval-gated stubs only; AST calculator (no `eval`); loopback-only HUD;
keys via environment; no telemetry.
