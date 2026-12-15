"""Collect wake-word training samples from your mic.

Usage (needs voice extras: uv sync --extra voice):
  python scripts/collect_wake_samples.py --phrase ultron --count 20

Say the phrase each time you are prompted; utterances save as wav files in
data/wake_samples/<phrase>/. Use them to train a custom openWakeWord ONNX
model (see openWakeWord docs / Colab) or export a Porcupine keyword (.ppn)
in the Picovoice console, then point the detector at it:
  ULTRON_WAKE_MODEL_PATH=data/wake_models/ultron.onnx jarvis-ultron --listen --wake openwakeword
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import wave

sys.path.insert(0, "src")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--phrase", default="jarvis")
    p.add_argument("--count", type=int, default=20)
    p.add_argument("--out", default=None)
    args = p.parse_args()

    from jarvis_ultron.listen import MicListener

    out = args.out or os.path.join("data", "wake_samples", args.phrase)
    os.makedirs(out, exist_ok=True)
    listener = MicListener()
    manifest = []
    for i in range(args.count):
        input(f"Sample {i + 1}/{args.count}: say '{args.phrase}' now, then Enter...")
        audio = listener.capture()
        if not audio:
            print("  (silence captured, skipped)")
            continue
        path = os.path.join(out, f"sample_{i:02d}.wav")
        with wave.open(path, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16000)
            wf.writeframes(audio)
        manifest.append(path)
        print(f"  saved {path} ({len(audio)} bytes)")
    with open(os.path.join(out, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump({"phrase": args.phrase, "samples": manifest}, f, indent=2)
    print(f"Collected {len(manifest)} samples in {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
