"""Train a custom wake-word model (.npz logistic head on openWakeWord embeddings).

Synthetic positives are generated with the local Piper voices (all personas,
several pitch/speed scales, gain + noise variants); negatives are other
phrases + silence. Features are the 16x96 openWakeWord embedding windows.
Validation is held out by length-scale (1.3) so metrics reflect unseen rates.

Setup: uv sync --extra wake --extra piper && python scripts/download_piper_voices.py
Run:   python scripts/train_wake.py --phrase ultron
Use:   ULTRON_WAKE_MODEL_PATH=data/wake_models/ultron.npz jarvis-ultron --listen --wake custom
       (or just leave the file at data/wake_models/<phrase>.npz -- it's the default)
For real-voice models, collect mic samples with scripts/collect_wake_samples.py
and extend POSITIVE augmentation there; synthetic-only models generalize to
real voices imperfectly -- validate with your own recordings before relying on it.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import os
import sys
import tempfile

sys.path.insert(0, "src")

import numpy as np

NEGATIVE_PHRASES = [
    "what time is it", "hello there my friend", "turn up the volume please",
    "thank you very much", "open the pod bay doors", "good morning",
    "set a timer for five minutes", "tell me a joke",
]
TRAIN_SCALES = [0.85, 1.0, 1.15]
VAL_SCALE = 1.3


def synth_samples(tts, text, persona, scale):
    from jarvis_ultron.listen import frames_from_wav

    p = dataclasses.replace(persona, piper_length_scale=scale)
    data = tts.synthesize_wav(text, p)
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        f.write(data)
        path = f.name
    try:
        frames = b"".join(frames_from_wav(path))
    finally:
        os.unlink(path)
    return np.frombuffer(frames, dtype=np.int16)


def extract_windows(model, samples: np.ndarray, input_size: int = 16) -> list[np.ndarray]:
    model.reset()
    padded = np.concatenate([np.zeros(16000, dtype=np.int16), samples, np.zeros(16000, dtype=np.int16)])
    windows = []
    for i in range(0, len(padded) - 1279, 1280):
        model.predict(padded[i:i + 1280])
        if i // 1280 < 12:  # let the embedding buffer fill first (~1s)
            continue
        feat = np.asarray(model.preprocessor.get_features(input_size), dtype=np.float64).flatten()
        if feat.size:
            windows.append(feat)
    return windows


def augment(rng: np.random.Generator, samples: np.ndarray, kind: str) -> np.ndarray:
    if kind == "clean":
        return samples
    if kind == "quiet":
        return (samples.astype(np.float32) * 0.6).astype(np.int16)
    noisy = samples.astype(np.float32) + rng.normal(0, 400, size=len(samples)).astype(np.float32)
    return np.clip(noisy, -32768, 32767).astype(np.int16)


def real_samples(model, samples_dir: str, input_size: int) -> list[np.ndarray]:
    """Load mic-recorded wav samples (manifest.json or sample_*.wav)."""
    import glob
    import wave

    manifest = os.path.join(samples_dir, "manifest.json")
    paths: list[str] = []
    if os.path.exists(manifest):
        with open(manifest, encoding="utf-8") as f:
            paths = [p for p in json.load(f).get("samples", []) if os.path.exists(p)]
    if not paths:
        paths = sorted(glob.glob(os.path.join(samples_dir, "sample_*.wav")))
    windows: list[np.ndarray] = []
    for path in paths:
        with wave.open(path, "rb") as wf:
            if wf.getnchannels() != 1 or wf.getsampwidth() != 2:
                continue
            samples = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)
        windows.extend(extract_windows(model, samples, input_size))
    return windows


def build_dataset(tts, model, phrase: str, real_dir: str | None = None):
    from jarvis_ultron.modes import PERSONAS

    rng = np.random.default_rng(7)
    input_size = int(model.model_inputs.get("hey_jarvis", 16))
    X_train, y_train, X_val, y_val = [], [], [], []
    val_groups: list[tuple[int, int, int]] = []  # (start, end, label) per validation clip

    def add(samples, label, is_val):
        wins = extract_windows(model, samples, input_size)
        if is_val:
            start = len(X_val)
            X_val.extend(wins)
            y_val.extend([label] * len(wins))
            if wins:
                val_groups.append((start, len(X_val), label))
        else:
            X_train.extend(wins)
            y_train.extend([label] * len(wins))

    pos_texts = [f"hey {phrase}", phrase]
    for persona in PERSONAS.values():
        for scale in TRAIN_SCALES + [VAL_SCALE]:
            is_val = scale == VAL_SCALE
            for text in pos_texts:
                base = synth_samples(tts, text, persona, scale)
                for kind in ("clean", "quiet", "noisy"):
                    add(augment(rng, base, kind), 1, is_val)
            for text in NEGATIVE_PHRASES:
                add(synth_samples(tts, text, persona, scale), 0, is_val)
    silence = np.zeros(16000 * 3, dtype=np.int16)
    add(silence, 0, False)
    add(silence, 0, True)

    if real_dir:
        real_windows = real_samples(model, real_dir, input_size)
        X_train.extend(real_windows)
        y_train.extend([1] * len(real_windows))
        print(f"added {len(real_windows)} real voice windows from {real_dir}")

    return (np.array(X_train), np.array(y_train), np.array(X_val), np.array(y_val), val_groups)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--phrase", default="ultron")
    ap.add_argument("--out", default=None)
    ap.add_argument("--voices-dir", default="data/piper")
    ap.add_argument("--real-samples", default=None, help="dir of mic-recorded wavs from collect_wake_samples.py (merged as positives)")
    args = ap.parse_args()

    from openwakeword.model import Model
    from openwakeword.utils import download_models

    try:
        download_models()
    except Exception:
        pass
    from jarvis_ultron.voice import PiperTTS

    tts = PiperTTS(voices_dir=args.voices_dir)
    model = Model(wakeword_models=["hey_jarvis"], inference_framework="onnx")
    print("extracting features (synthetic positives/negatives)...")
    X_train, y_train, X_val, y_val, val_groups = build_dataset(tts, model, args.phrase, args.real_samples)
    print(f"train windows={len(X_train)} (pos={int(y_train.sum())})  val windows={len(X_val)} (pos={int(y_val.sum())}) clips={len(val_groups)}")

    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import f1_score, precision_score, recall_score

    clf = LogisticRegression(max_iter=1000, class_weight="balanced", C=1.0)
    clf.fit(X_train, y_train)
    probs = clf.predict_proba(X_val)[:, 1]
    # Clip-level threshold: the detector fires when ANY window in the clip
    # exceeds the threshold, so tune for that (per-window tuning picks
    # thresholds far too low and false-positives on whole phrases).
    clip_scores = np.array([probs[s:e].max() if e > s else 0.0 for s, e, _ in val_groups])
    clip_labels = np.array([label for _, _, label in val_groups])
    best_t, best_f1 = 0.5, -1.0
    for t in np.arange(0.05, 0.99, 0.01):
        f1 = f1_score(clip_labels, clip_scores >= t, zero_division=0)
        if f1 > best_f1:
            best_f1, best_t = float(f1), float(t)
    pred = clip_scores >= best_t
    print(f"validation (clip-level) @threshold={best_t:.2f}: precision={precision_score(clip_labels, pred, zero_division=0):.3f} "
          f"recall={recall_score(clip_labels, pred, zero_division=0):.3f} f1={best_f1:.3f}")

    out = args.out or os.path.join("data", "wake_models", f"{args.phrase}.npz")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    np.savez(out, coef=clf.coef_[0].astype(np.float32), intercept=clf.intercept_.astype(np.float32),
             threshold=np.float32(best_t), phrase=np.array(args.phrase))
    print(f"saved {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
