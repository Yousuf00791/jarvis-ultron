from __future__ import annotations

import argparse
import os

from .app import Assistant
from .config import Settings
from .hud import make_server
from .modes import Mode
from .voice import make_tts


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="jarvis-ultron", description="JARVIS / FRIDAY / ULTRON modes assistant (scaffold)")
    p.add_argument("--mode", default="jarvis", choices=[m.value for m in Mode], help="starting persona")
    p.add_argument("--brain", default=None, choices=["mock", "ollama", "openrouter"], help="brain provider (default: env JARVIS_BRAIN or mock)")
    p.add_argument("--db", default=None, help="SQLite memory path")
    p.add_argument("--speak", action="store_true", help="use pyttsx3 TTS if installed (else prints)")
    p.add_argument("--allow-actions", action="store_true", help="permit stub side-effect tools (still stubs in scaffold)")
    p.add_argument("--once", default=None, help="handle one message and exit")
    p.add_argument("--listen", action="store_true", help="mic voice loop (needs --extra voice; implies --speak)")
    p.add_argument("--whisper-model", default="base", help="faster-whisper model size: tiny|base|small|medium|large-v3 (default base)")
    p.add_argument("--listen-max-turns", type=int, default=0, help="0 = listen forever until exit word")
    p.add_argument("--hud", type=int, default=None, metavar="PORT", help="serve HUD on this port and exit CLI loop")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    settings = Settings.from_env()
    if args.brain:
        settings.brain = args.brain
    if args.db:
        settings.db_path = args.db
    if args.allow_actions:
        settings.allow_actions = True

    # Ensure parent dir for file-backed DB exists
    if settings.db_path != ":memory:":
        parent = os.path.dirname(os.path.abspath(settings.db_path))
        os.makedirs(parent, exist_ok=True)

    if args.listen:
        args.speak = True

    assistant = Assistant(settings=settings, tts=make_tts(args.speak), mode=Mode(args.mode))

    if args.listen:
        import sys
        import threading

        from .listen import ListenLoop, MicListener
        from .voice import FasterWhisperSTT

        if args.hud:
            hud_server = make_server("127.0.0.1", args.hud, assistant)
            threading.Thread(target=hud_server.serve_forever, daemon=True).start()
            print(f"HUD: http://127.0.0.1:{args.hud}/")

        try:
            loop = ListenLoop(assistant, MicListener(), FasterWhisperSTT(model_size=args.whisper_model))
            loop.run_forever(max_turns=args.listen_max_turns)
        except RuntimeError as e:
            print(f"Voice loop unavailable: {e}", file=sys.stderr)
            return 2
        return 0

    if args.hud:
        server = make_server("127.0.0.1", args.hud, assistant)
        print(f"HUD: http://127.0.0.1:{args.hud}/  (Ctrl+C to stop)")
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
