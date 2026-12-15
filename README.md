# JARVIS + ULTRON — modes assistant (scaffold)

One assistant, **three switchable personas**, built clean-room from the patterns
found in the deep scrape (`../Jarvis-Ultron-Deep-Scrape.md`): OpenUltron's voice
layer on Stanford's OpenJarvis, `isair/jarvis`, `Gityus13/jarvis` mode-switching.

| Mode | Persona | Wake word | Voice rate | HUD color |
|---|---|---|---|---|
| **JARVIS** | Composed, dry, efficient butler | "Jarvis" | 165 | sky `#38bdf8` |
| **FRIDAY** | Fast, direct, no preamble | "Friday" | 195 | green `#34d399` |
| **ULTRON** | Cold, clinical, deliberate | "Ultron" | 125 | red `#fb7185` |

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

## Voice loop (optional, needs mic + extras)

```powershell
uv sync --extra voice
uv run jarvis-ultron --listen --whisper-model tiny   # tiny = fastest first run; base = better accuracy
```

Mic (sounddevice, 16kHz) → energy-VAD silence detection → faster-whisper STT
(offline, model downloads on first use) → assistant → pyttsx3 speech.
Say "exit" to stop. Note: TTS is blocking, so true barge-in interruption is
not yet implemented (see Roadmap). First run downloads the Whisper model.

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
  brain.py    # Brain protocol: Mock / Ollama / OpenRouter (all mock-fallback)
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
