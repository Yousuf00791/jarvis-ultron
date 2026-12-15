"""Download Piper voice models (one per persona) into data/piper/.

JARVIS  en_GB-alan-medium                     (British male)
FRIDAY  en_US-amy-medium                      (American female, run faster)
ULTRON  en_GB-northern_english_male-medium    (+ length_scale 1.25 in code)
Source: rhasspy/piper-voices on Hugging Face.
"""
from __future__ import annotations

import os
import sys
import urllib.request

BASE = "https://huggingface.co/rhasspy/piper-voices/resolve/main"
VOICES = [
    "en/en_GB/alan/medium/en_GB-alan-medium.onnx",
    "en/en_US/amy/medium/en_US-amy-medium.onnx",
    "en/en_GB/northern_english_male/medium/en_GB-northern_english_male-medium.onnx",
]
CHUNK = 1024 * 1024


def download(url: str, dest: str) -> None:
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        print(f"skip (exists): {dest}")
        return
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    print(f"downloading {url} -> {dest}")
    req = urllib.request.Request(url, headers={"User-Agent": "jarvis-ultron/0.1"})
    with urllib.request.urlopen(req, timeout=120) as resp, open(dest, "wb") as f:
        while True:
            chunk = resp.read(CHUNK)
            if not chunk:
                break
            f.write(chunk)


def main(out_dir: str = "data/piper") -> int:
    for rel in VOICES:
        name = os.path.basename(rel)
        download(f"{BASE}/{rel}", os.path.join(out_dir, name))
        download(f"{BASE}/{rel}.json", os.path.join(out_dir, name + ".json"))
    print("Piper voices ready in", out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "data/piper"))
