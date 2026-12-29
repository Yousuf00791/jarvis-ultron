# JARVIS + ULTRON — modes assistant (scaffold)

One assistant, **three switchable personas**, built clean-room from the patterns
found in the deep scrape (`../Jarvis-Ultron-Deep-Scrape.md`): OpenUltron's voice
layer on Stanford's OpenJarvis, `isair/jarvis`, `Gityus13/jarvis` mode-switching.

| Mode | Persona | Wake word | Voice rate | HUD color |
|---|---|---|---|---|
| **JARVIS** | Composed, dry, efficient butler | "Jarvis" | 165 | holographic cyan `#5ff2ff` |
| **FRIDAY** | Fast, direct, no preamble | "Friday" | 195 | amber `#ffb545` |
| **ULTRON** | Cold, clinical, deliberate | "Ultron" | 125 | red `#ff453a` |

Switch any time: say `switch to ultron`, use `/mode friday`, prefix with a wake
word (`Ultron, what time is it`), or click the HUD.

## Quickstart — zero dependencies, no keys, no mic

```powershell
cd C:\Users\HP\Desktop\jarvis-ultron
$env:PYTHONPATH = "src"
python -m jarvis_ultron.cli --once "Ultron, what time is it?"
python -m jarvis_ultron.cli            # interactive REPL (type "help")
python -m jarvis_ultron.cli --hud 8765 # HUD orb at http://127.0.0.1:8765/
```

…or with uv (creates a venv, exposes the `jarvis-ultron` command):

```powershell
uv sync
uv run jarvis-ultron --mode ultron
uv run jarvis-ultron --hud 8765
```

## Features

**Tools** (approval-gated by persona — say `approve` to allow a blocked action, or pass `--allow-actions`):
PC apps/URLs, clipboard, media keys, system info, keyless weather (Open-Meteo) + web search
(DuckDuckGo Lite/Bing fallback chain), Playwright page fetch, screenshots + local vision
describe-screen (Ollama), reminders/timers, morning brief, deep-research reports with sources,
FTS5 knowledge search + triples, Gmail/Calendar, Android via ADB, external MCP servers (stdio),
Telegram bot (text + voice notes, locked to your chat id).
Sandboxed workspace file tools (list/read/search/write) + gated `run_command`, semantic memory
search (`--embed hash|ollama`, auto re-index on model change), scheduled jobs (`--job Name:30:query`,
checked by the listen loop/REPL), HUD chat + `/api/trigger` webhook + `/api/reminders`,
browser screenshots, presets (`--preset morning-digest|deep-research|code-assistant|scheduled-monitor`),
optional external OpenJarvis delegation (`--openjarvis-query` with `OPENJARVIS_COMMAND`),
OpenCode CLI delegation (`--opencode-query`, gated `ask_opencode` tool) and OmniRoute brain
(`--brain omniroute`) sharing one local router, address
learning (*"call me Alex"*), and a built-in eval harness (`--eval`, 10/10).

**Voice:** faster-whisper mic loop, `--barge-in` (mic interrupts speech), wake-word detectors
(`--wake transcript|openwakeword|porcupine` — openWakeWord currently maps all personas to its
`hey_jarvis` model), TTS engines `--tts print|pyttsx3|kokoro` (Kokoro voices per persona).

**Extras setup:**
```powershell
uv sync --extra voice --extra tools --extra browser --extra wake   # core features
uv run playwright install chromium                                  # browser_fetch binary
uv sync --extra kokoro                                              # neural TTS (heavy: torch)
uv sync --extra piper && python scripts/download_piper_voices.py    # Piper TTS voices (~180MB, gitignored)
ollama pull nomic-embed-text                                        # real semantic memory (--embed ollama)
python scripts/train_wake.py --phrase ultron                        # custom wake models (synthetic Piper; see script caveats)
python scripts/train_wake.py --phrase friday                        # trained friday.npz/ultron.npz ship in data/wake_models/
python scripts/collect_wake_samples.py --phrase ultron --count 20 --auto   # hands-free: just say the phrase, pause, repeat
python scripts/train_wake.py --phrase ultron --real-samples data/wake_samples/ultron  # retrain on YOUR voice
python scripts/google_auth.py client_secret.json                    # Gmail/Calendar OAuth once
$env:TELEGRAM_BOT_TOKEN="..."; $env:TELEGRAM_ALLOWED_CHAT="123456"  # then: jarvis-ultron --telegram
```
**OpenJarvis delegation (live-verified):** upstream `openjarvis` 1.0.4 installed in a separate
Python 3.11 venv at `C:\Users\HP\Desktop\open-jarvis-ref\.venv` (PyPI requires Python <3.14).
Point this project at it:
```powershell
$env:OPENJARVIS_COMMAND='["C:\\Users\\HP\\Desktop\\open-jarvis-ref\\.venv\\Scripts\\jarvis.exe","ask","--engine","ollama","-m","qwen3.5:2b","--no-stream","--agent",""]'
uv run jarvis-ultron --openjarvis-query "what is 2 times 2?"
```
Expect the upstream banner + answer, plus a harmless `openjarvis_rust` rate-limiter warning
(the optional Rust bridge isn't installed). Native `--preset` commands need no external install.

**OpenCode + OmniRoute (live-verified):** OmniRoute is a local OpenAI-compatible router
(`http://127.0.0.1:20128/v1`) and OpenCode is configured with it as its `omniroute` provider
(`~/.config/opencode/opencode.json`). jarvis-ultron connects to both sides:
- **Brain:** `--brain omniroute` (or `JARVIS_BRAIN=omniroute`) sends chat to OmniRoute
  (`OMNIROUTE_BASE_URL`, `OMNIROUTE_API_KEY`, `OMNIROUTE_MODEL`, default
  `kiro/claude-sonnet-4.5`; falls back to mock when the router is down).
- **Delegation:** `--opencode-query "..."` (and the approval-gated `ask_opencode` tool) runs
  the local OpenCode CLI with `--standalone`, routing through `OPENCODE_MODEL`
  (e.g. `omniroute/kiro/claude-sonnet-4.5`; empty uses OpenCode's configured default).
  Executable lookup: `OPENCODE_COMMAND` > `OPENCODE_PATH` > `~/.opencode/bin/opencode.exe`
  > PATH > Rune desktop's bundled `opencode-cli.exe`.
- **HUD:** an `omniroute` service card polls the router's HTTP endpoint, so the HUD shows
  whether OmniRoute is up and can start/stop it (`OMNIROUTE_HOME`, default
  `~/.omniroute`, plus a Node >= 22.22 runtime; a portable Node under
  `~/.omniroute/runtime/node24/` is detected automatically).

Start OmniRoute's dev server (needs Node >= 22.22; loopback only):
```powershell
cd $env:USERPROFILE\.omniroute
$env:PORT="20128"; $env:HOST="127.0.0.1"
node scripts/dev/run-next.mjs dev        # or your portable node.exe path
```
```powershell
uv run jarvis-ultron --brain omniroute --once "hello"
uv run jarvis-ultron --opencode-query "Reply with exactly: OK"
```

MCP servers: `--mcp-config servers.json` where the file is `[{"name":"fs","command":["npx","-y","@modelcontextprotocol/server-filesystem","C:\\path"]}]`.
Android: install platform-tools, connect device with USB debugging, or set `--adb-path`.
Modes gate side effects differently: JARVIS asks first, FRIDAY auto-runs confirms with
`--allow-actions` but never dangerous ones, ULTRON auto-runs with `--allow-actions`.
Single-file exe: `powershell -ExecutionPolicy Bypass -File scripts\build.ps1` → `dist\jarvis-ultron.exe`
(trimmed build ~143 MB; wake/playwright/kokoro modules excluded from the exe — use `uv run` for those).

## Voice loop (optional, needs mic + extras)

```powershell
uv sync --extra voice
uv run jarvis-ultron --listen --whisper-model tiny   # tiny = fastest first run; base = better accuracy
```

Mic (sounddevice, 16kHz) → energy-VAD silence detection → faster-whisper STT
(offline, model downloads on first use) → assistant → pyttsx3 speech.
Say "exit" to stop. Note: TTS is blocking, so true barge-in interruption is
not yet implemented (see Roadmap). First run downloads the Whisper model.

## HUD — conversation-first command interface
The conversation is the hero: a large scrollable, focusable transcript with 14px
wrapping text; the Fresnel orb is demoted to a 140px status eye at bottom-right.
The **MIC** button uses the backend mic + faster-whisper for real push-to-talk
(`/api/listen-once`, `/api/partial` for interim text); in HUD mode the continuous
mic loop is disabled so push-to-talk owns the device. Personas have distinct
greetings and motion signatures (JARVIS precise, FRIDAY fast, ULTRON slow).
See `docs/DESIGN-TOKENS.md` and `docs/DESIGN-REVIEW-2026-12-19.md`.
Five visual concepts are archived in `web/concepts/*.html`.

## HUD stack (installed from the GitHub research)
The command interface is now built with real open-source tooling:
- **Style Dictionary** — `web/tokens.json` → `src/jarvis_ultron/static/tokens.css`
- **Tailwind CSS 4 + daisyUI 5** — `web/input.css` → `static/app.css`
- **three.js + GSAP** — wireframe orb and persona color transitions (`web/hud.js`)
- **axe-core + Playwright** — WCAG and visual verification

Rebuild assets after editing any `web/*` file:
```powershell
powershell -ExecutionPolicy Bypass -File scripts\build_hud.ps1
```
The Python stdlib server serves the bundled assets from `/static/`; no frontend runtime
or Node process is needed to run the assistant.

## Try this

```
you> remember that my name is Yousuf
you> what is my name?                  → recall from SQLite memory
you> what is 25 times 4               → instant local calc (no model call)
you> switch to ultron
you> tell me a joke
you> switch to friday                  → "No jokes. Ask me something useful."
you> /mode jarvis
```

## Brains (all fall back to offline mock if unavailable)

| `--brain` | What | Config |
|---|---|---|
| `mock` (default) | Deterministic offline replies — proves the pipeline with no setup | — |
| `ollama` | Local model via Ollama HTTP API (`think` disabled for latency — qwen3.5 thinking tokens otherwise take ~60s+/reply on CPU) | `OLLAMA_MODEL` (default `qwen3.5:2b`), `OLLAMA_BASE` |
| `openrouter` | OpenRouter chat API (free `:free` models work) | `OPENROUTER_API_KEY`, `OPENROUTER_MODEL` |
| `omniroute` | Local OmniRoute router (OpenAI-compatible, shared with OpenCode) | `OMNIROUTE_BASE_URL` (default `http://127.0.0.1:20128/v1`), `OMNIROUTE_API_KEY`, `OMNIROUTE_MODEL` (default `kiro/claude-sonnet-4.5`) |

Copy `.env.example` values into your environment — **never commit keys**.
The scaffold has no dotenv loader; set env vars in your shell, e.g.:

```powershell
$env:JARVIS_BRAIN="ollama"; $env:OLLAMA_MODEL="qwen3.5:2b"
```

## Architecture (the copied pattern, minus the heavy parts)

```
text/voice ─▶ wake-word + mode detect ─▶ router (instant local: time, calc,
             memory, mode-switch) ─miss─▶ brain (persona prompt + known facts)
             ─▶ TTS (print / pyttsx3, rate per persona) ─▶ SQLite memory log
HUD: stdlib http.server — GET / (orb page), GET /api/state, POST /api/mode
```

Mic loop + faster-whisper + pyttsx3 are in (`listen.py`, `--listen`, `--extra voice`).
Intentionally **not** in the scaffold yet: Kokoro/ElevenLabs TTS, barge-in
interruption, PC-control tools, MCP client, OpenJarvis framework integration.
Each is a marked extension point (`tools.open_app_stub`, `brain.Brain`
protocol) — see Roadmap in `docs/DESIGN.md`.

## Safety defaults

- Side-effecting tools are **stubbed behind an approval gate** (`--allow-actions`
  still only stubs) — nothing executes from voice/text in this scaffold.
- Calculator uses AST evaluation, never `eval()`; letters are rejected.
- HUD binds `127.0.0.1` only. Secrets (if any) go in env vars, never code/logs.

## Tests

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
```

## Layout

```
src/jarvis_ultron/
  modes.py    # Persona definitions (JARVIS/FRIDAY/ULTRON), wake-word parsing
  router.py   # Instant local intents: time, calc, memory, switch, jokes, help
  brain.py    # Brain protocol: Mock / Ollama / OpenRouter / OmniRoute (all mock-fallback)
  memory.py   # SQLite facts + conversation log
  tools.py    # safe_calc (AST), time/date, approval-gated stubs
  voice.py    # PrintTTS / Pyttsx3TTS, TextSTT, FasterWhisperSTT
  listen.py   # MicListener (sounddevice), energy-VAD, ListenLoop
  app.py      # Assistant orchestrator
  hud.py      # Stdlib HUD server (orb page + /api/state + /api/mode)
  cli.py      # REPL, --once, --hud, --mode, --brain
docs/DESIGN.md
tests/
```
