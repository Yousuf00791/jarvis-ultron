"""Collect wake-word training samples from your mic.

Interactive (one Enter per sample):
  python scripts/collect_wake_samples.py --phrase ultron --count 20

Hands-free (no keyboard -- just say the phrase, pause, repeat):
  python scripts/collect_wake_samples.py --phrase ultron --count 20 --auto

Utterances save as 16kHz wav files in data/wake_samples/<phrase>/ with a
manifest.json. Feed them to the trainer with:
  python scripts/train_wake.py --phrase ultron --real-samples data/wake_samples/ultron

Then point the detector at data/wake_models/<phrase>.npz (the default) or set
<PHRASE>_WAKE_MODEL_PATH, and run with --wake custom.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import wave

sys.path.insert(0, "src")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--phrase", default="jarvis")
    p.add_argument("--count", type=int, default=20)
    p.add_argument("--out", default=None)
    p.add_argument("--auto", action="store_true", help="hands-free: capture each utterance via VAD, no Enter needed")
    p.add_argument("--wait-seconds", type=int, default=90, help="max wait per utterance in --auto mode")
    args = p.parse_args()

    from jarvis_ultron.listen import MicListener

    out = args.out or os.path.join("data", "wake_samples", args.phrase)
    os.makedirs(out, exist_ok=True)
    listener = MicListener()
    manifest = []
    for i in range(args.count):
        if args.auto:
            print(f"Sample {i + 1}/{args.count}: say '{args.phrase}' now (listening up to {args.wait_seconds}s)...")
            deadline = time.time() + args.wait_seconds
            audio = b""
            while time.time() < deadline:
                audio = listener.capture()
                if audio:
                    break
                time.sleep(0.25)
        else:
            input(f"Sample {i + 1}/{args.count}: say '{args.phrase}' now, then Enter...")
            audio = listener.capture()
        if not audio:
            print("  (no speech captured, skipped)")
            continue
        path = os.path.join(out, f"sample_{i:02d}.wav")
        with wave.open(path, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16000)
            wf.writeframes(audio)
        manifest.append(path)
        print(f"  saved {path} ({len(audio)} bytes)")
        time.sleep(0.4)  # let the tail of the phrase settle in --auto mode
    with open(os.path.join(out, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump({"phrase": args.phrase, "samples": manifest}, f, indent=2)
    print(f"Collected {len(manifest)} samples in {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
