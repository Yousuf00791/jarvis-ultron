from __future__ import annotations

import argparse
import os
import sys

from .app import Assistant
from .config import Settings
from .hud import make_server
from .modes import Mode
from .voice import make_tts


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="jarvis-ultron", description="JARVIS / FRIDAY / ULTRON modes assistant (scaffold)")
    p.add_argument("--mode", default="jarvis", choices=[m.value for m in Mode], help="starting persona")
    p.add_argument("--brain", default=None, choices=["mock", "ollama", "openrouter", "omniroute"], help="brain provider (default: env JARVIS_BRAIN or mock)")
    p.add_argument("--db", default=None, help="SQLite memory path")
    p.add_argument("--speak", action="store_true", help="use pyttsx3 TTS if installed (else prints)")
    p.add_argument("--tts", default=None, choices=["print", "pyttsx3", "kokoro", "piper"], help="TTS engine (default: pyttsx3 if --speak/--listen else print)")
    p.add_argument("--stream", action="store_true", help="streaming partial transcripts while listening (--listen)")
    p.add_argument("--barge-in", action="store_true", help="interrupt speech when the mic hears you again")
    p.add_argument("--wake", default="transcript", choices=["transcript", "openwakeword", "porcupine", "custom"], help="wake-word detector (custom = trained .npz model)")
    p.add_argument("--mcp-config", default=None, help="JSON file: [{name, command:[...]}] MCP stdio servers")
    p.add_argument("--telegram", action="store_true", help="run Telegram bot (needs TELEGRAM_BOT_TOKEN env)")
    p.add_argument("--google-token", default=None, help="Google OAuth token file (default data/google_token.json)")
    p.add_argument("--adb-path", default=None, help="adb executable path")
    p.add_argument("--embed", default=None, choices=["hash", "ollama"], help="memory embedder (default: env JARVIS_EMBED or hash)")
    p.add_argument("--workspace", default=None, help="sandbox root for file/shell tools (default: cwd)")
    p.add_argument("--job", action="append", default=[], metavar="NAME:MINUTES:QUERY", help="scheduled job, repeatable")
    p.add_argument("--eval", action="store_true", help="run built-in eval cases and exit")
    p.add_argument("--preset", default=None, choices=["morning-digest", "deep-research", "code-assistant", "scheduled-monitor"], help="run a preset and exit")
    p.add_argument("--preset-query", default="", help="query for --preset deep-research")
    p.add_argument("--openjarvis-query", default=None, help="ask an external OpenJarvis install (OPENJARVIS_COMMAND)")
    p.add_argument("--opencode-query", default=None, help="delegate one prompt to the local OpenCode CLI (OPENCODE_PATH / OPENCODE_MODEL)")
    p.add_argument("--opencode-model", default=None, help="override provider/model for --opencode-query (e.g. omniroute/kiro/claude-sonnet-4.5)")
    p.add_argument("--audio-file", default=None, help="transcribe a wav file through the listening pipeline and exit")
    p.add_argument("--allow-actions", action="store_true", help="permit stub side-effect tools (still stubs in scaffold)")
    p.add_argument("--once", default=None, help="handle one message and exit")
    p.add_argument("--listen", action="store_true", help="mic voice loop (needs --extra voice; implies --speak)")
    p.add_argument("--whisper-model", default="base", help="faster-whisper model size: tiny|base|small|medium|large-v3 (default base)")
    p.add_argument("--listen-max-turns", type=int, default=0, help="0 = listen forever until exit word")
    p.add_argument("--hud", type=int, default=None, metavar="PORT", help="serve HUD on this port and exit CLI loop")
    p.add_argument("--ssl-cert", default=None, help="SSL certificate file for HTTPS (enables TLS)")
    p.add_argument("--ssl-key", default=None, help="SSL private key file for HTTPS (enables TLS)")
    return p


def main(argv=None) -> int:
    try:  # Windows consoles may be cp1252; never crash on emoji replies
        import sys

        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    args = build_parser().parse_args(argv)
    settings = Settings.from_env()
    if args.brain:
        settings.brain = args.brain
    if args.db:
        settings.db_path = args.db
    if args.allow_actions:
        settings.allow_actions = True
    if args.embed:
        settings.embed = args.embed
    if args.workspace:
        settings.workspace = args.workspace

    # Ensure parent dir for file-backed DB exists
    if settings.db_path != ":memory:":
        parent = os.path.dirname(os.path.abspath(settings.db_path))
        os.makedirs(parent, exist_ok=True)

    engine = args.tts or ("pyttsx3" if (args.speak or args.listen) else "print")

    google_client = None
    if args.google_token:
        from .google import GoogleClient

        google_client = GoogleClient(token_path=args.google_token)
    adb_client = None
    if args.adb_path:
        from .adb import AdbClient

        adb_client = AdbClient(adb_path=args.adb_path)

    mcp_clients = []
    if args.mcp_config:
        import json

        from .mcp_client import McpClient

        try:
            with open(args.mcp_config, encoding="utf-8") as f:
                entries = json.load(f)
            if not isinstance(entries, list):
                raise ValueError("expected a JSON list of {name, command} entries")
        except (OSError, ValueError) as e:
            print(f"Invalid --mcp-config {args.mcp_config!r}: {e}", file=sys.stderr)
            return 2
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            mcp_clients.append(McpClient(entry.get("name", "mcp"), command=list(entry.get("command") or [])))

    assistant = Assistant(
        settings=settings,
        tts=make_tts(engine=engine, piper_dir=settings.piper_dir),
        mode=Mode(args.mode),
        google=google_client,
        adb=adb_client,
        mcp_clients=mcp_clients,
    )

    for spec in args.job or []:
        parts = spec.split(":", 2)
        if len(parts) != 3 or not parts[0].strip():
            print(f"Invalid --job {spec!r} (expected NAME:MINUTES:QUERY)", file=sys.stderr)
            return 2
        try:
            minutes = int(parts[1])
        except ValueError:
            minutes = 0
        if minutes <= 0:
            print(f"Invalid --job {spec!r} (expected NAME:MINUTES:QUERY, MINUTES > 0)", file=sys.stderr)
            return 2
        assistant.memory.add_job_if_new(parts[0], minutes, parts[2])

    if args.eval:
        from dataclasses import replace

        from .evals import run_evals
        from .memory import MemoryStore

        # Evals write facts ("my name is EvalUser"); never let them touch the
        # configured memory DB.
        eval_assistant = Assistant(
            settings=replace(settings, db_path=":memory:"),
            tts=make_tts(engine="print"),
            mode=Mode(args.mode),
            memory=MemoryStore(":memory:"),
        )
        summary = run_evals(eval_assistant)
        return 0 if summary["passed"] == summary["total"] else 1

    if args.openjarvis_query is not None:
        from .presets import OpenJarvisAdapter

        try:
            print(OpenJarvisAdapter().ask(args.openjarvis_query))
        except Exception as e:
            print(f"OpenJarvis unavailable: {e}", file=sys.stderr)
            return 2
        return 0

    if args.opencode_query is not None:
        from .presets import OpenCodeAdapter

        try:
            model = args.opencode_model or settings.opencode_model or None
            print(OpenCodeAdapter(model=model).ask(args.opencode_query))
        except Exception as e:
            print(f"OpenCode unavailable: {e}", file=sys.stderr)
            return 2
        return 0

    if args.audio_file:
        from .listen import AudioFileListener, ListenLoop
        from .voice import FasterWhisperSTT

        try:
            loop = ListenLoop(
                assistant, AudioFileListener(args.audio_file),
                FasterWhisperSTT(model_size=args.whisper_model),
                stream=args.stream,
                on_partial=(lambda t: print(f"[hearing] {t}")) if args.stream else None,
            )
            loop.run_once()
        except (RuntimeError, OSError) as e:
            print(f"Audio file failed: {e}", file=sys.stderr)
            return 2
        return 0

    if args.preset:
        from .presets import run_preset

        try:
            print(run_preset(args.preset, assistant, query=args.preset_query))
        except Exception as e:
            print(f"Preset failed: {e}", file=sys.stderr)
            return 2
        return 0

    if args.telegram:
        from .telegram import TelegramBot
        from .voice import FasterWhisperSTT

        token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
        if not token:
            print("TELEGRAM_BOT_TOKEN is not set.", file=sys.stderr)
            return 2
        def _reply_wav(text, persona):
            import tempfile

            import pyttsx3

            path = None
            try:
                with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
                    path = tf.name
                engine_obj = pyttsx3.init()
                try:
                    engine_obj.save_to_file(text, path)
                    engine_obj.runAndWait()
                finally:
                    try:
                        engine_obj.stop()
                    except Exception:
                        pass
                with open(path, "rb") as f:
                    return f.read()
            finally:
                if path:
                    try:
                        os.remove(path)
                    except OSError:
                        pass

        bot = TelegramBot(
            token, assistant,
            stt=FasterWhisperSTT(model_size=args.whisper_model),
            allowed_chat=os.environ.get("TELEGRAM_ALLOWED_CHAT") or None,
            tts_wav_fn=_reply_wav,
        )
        print("Telegram bot polling...")
        try:
            bot.run_polling()
        except KeyboardInterrupt:
            pass
        except Exception as e:
            print(f"Telegram bot stopped: {e}", file=sys.stderr)
            return 2
        return 0

    if args.listen:
        import threading
        import time

        from .listen import ListenLoop, MicListener
        from .voice import FasterWhisperSTT

        hud_server = None
        if args.hud:
            proto = "https" if args.ssl_cert and args.ssl_key else "http"
            hud_server = make_server(
                "127.0.0.1",
                args.hud,
                assistant,
                ssl_cert=args.ssl_cert,
                ssl_key=args.ssl_key,
            )
            print(f"HUD: {proto}://127.0.0.1:{args.hud}/ (push-to-talk via MIC)")

        try:
            from .wake import make_detector

            gate = make_detector(args.wake, wake_word=args.mode)
            def _partial(t):
                assistant.on_partial(t)
                if args.stream:
                    print(f"[hearing] {t}")

            loop = ListenLoop(assistant, MicListener(), FasterWhisperSTT(model_size=args.whisper_model),
                              barge_in=args.barge_in, wake_gate=gate,
                              scheduler=assistant.check_jobs if args.job else None,
                              stream=args.stream or args.hud is not None, on_partial=_partial)
            assistant.voice_loop = loop
            # In HUD mode the mic is owned by the MIC button only — a continuous
            # background loop would hold sounddevice and block push-to-talk.
            if hud_server is not None:
                def _tick():
                    while True:
                        time.sleep(60)
                        try:
                            assistant.check_jobs(speak=False)
                            assistant.maybe_compact()
                        except Exception:
                            pass
                threading.Thread(target=_tick, daemon=True).start()
                hud_server.serve_forever()
            else:
                loop.run_forever(max_turns=args.listen_max_turns)
        except RuntimeError as e:
            print(f"Voice loop unavailable: {e}", file=sys.stderr)
            return 2
        return 0

    if args.hud:
        proto = "https" if args.ssl_cert and args.ssl_key else "http"
        server = make_server(
            "127.0.0.1",
            args.hud,
            assistant,
            ssl_cert=args.ssl_cert,
            ssl_key=args.ssl_key,
        )
        print(f"HUD: {proto}://127.0.0.1:{args.hud}/  (Ctrl+C to stop)")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        return 0

    if args.once is not None:
        assistant.handle(args.once)
        return 0

    print(f"{assistant.persona.display} online. {assistant.persona.greeting}")
    print("Modes: /mode jarvis|friday|ultron · /exit to quit · 'help' for commands")
    while True:
        if args.job:
            assistant.check_jobs()
        try:
            user = input("you> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if user.strip().lower() in {"/exit", "/quit", "exit", "quit"}:
            break
        if user.strip():
            assistant.handle(user)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
