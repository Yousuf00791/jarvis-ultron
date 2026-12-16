"""Wake-word detectors (optional extras).

- transcript (default): always pass audio; wake word matched in the
  transcript by the app (existing behaviour, zero extra deps).
- openwakeword: on-device ONNX detector (`uv sync --extra wake`).
  Ships with a 'hey_jarvis' model; friday/ultron map to it until custom
  models are trained -- honest approximation, documented in README.
- porcupine: Picovoice Porcupine (needs PORCUPINE_ACCESS_KEY env).

Detector protocol: detect(audio_pcm16_16k: bytes) -> bool
"""
from __future__ import annotations

import os


class TranscriptWakeGate:
    def detect(self, audio: bytes) -> bool:
        return True


_MODEL_BY_WAKE = {"jarvis": "hey_jarvis", "friday": "hey_jarvis", "ultron": "hey_jarvis"}


class OpenWakeWordDetector:
    def __init__(self, wake_word: str = "jarvis", threshold: float = 0.5, _model_factory=None, model_path: str | None = None):
        self.wake_word = wake_word
        self.threshold = threshold
        self._factory = _model_factory
        self._model = None
        # Custom trained .onnx wins over the pretrained hey_jarvis model.
        self.model_path = model_path or os.environ.get(f"{wake_word.upper()}_WAKE_MODEL_PATH") or os.environ.get("WAKE_MODEL_PATH")

    def _load(self):
        if self._model is None:
            if self._factory is not None:
                self._model = self._factory(self.model_path or _MODEL_BY_WAKE.get(self.wake_word, "hey_jarvis"))
            else:
                try:
                    from openwakeword.model import Model  # type: ignore
                except ImportError as e:
                    raise RuntimeError("openwakeword is not installed. Run: uv sync --extra wake") from e
                try:  # ensure pretrained ONNX models exist (no-op if cached)
                    from openwakeword.utils import download_models  # type: ignore

                    download_models()
                except Exception:
                    pass
                name = self.model_path or _MODEL_BY_WAKE.get(self.wake_word, "hey_jarvis")
                try:  # ONNX only: default also tries TFLite models (needs tflite-runtime)
                    self._model = Model(wakeword_models=[name], inference_framework="onnx")
                except Exception:
                    self._model = Model(inference_framework="onnx")
        return self._model

    def detect(self, audio: bytes) -> bool:
        try:
            import numpy as np
        except ImportError:
            return True  # no numpy: behave like transcript gate rather than crash
        model = self._load()
        samples = np.frombuffer(bytes(audio), dtype=np.int16)
        chunk = 1280  # openWakeWord frame size @16kHz
        for i in range(0, len(samples), chunk):
            frame = samples[i:i + chunk]
            if len(frame) < chunk:
                break
            scores = model.predict(frame)
            if isinstance(scores, dict) and any(float(v) >= self.threshold for v in scores.values()):
                return True
        return False


class PorcupineDetector:
    def __init__(self, wake_word: str = "jarvis", access_key: str | None = None, _factory=None, keyword_path: str | None = None):
        self.wake_word = wake_word
        self.access_key = access_key or os.environ.get("PORCUPINE_ACCESS_KEY", "")
        self._factory = _factory
        self._handle = None
        self.keyword_path = keyword_path or os.environ.get("PORCUPINE_KEYWORD_PATH")

    def _load(self):
        if self._handle is None:
            if not self.access_key:
                raise RuntimeError("PORCUPINE_ACCESS_KEY is not set (see picovoice.com console).")
            if self._factory is not None:
                self._handle = self._factory(self.access_key, self.wake_word)
            else:
                try:
                    import pvporcupine  # type: ignore
                except ImportError as e:
                    raise RuntimeError("pvporcupine is not installed. Run: pip install pvporcupine") from e
                if self.keyword_path:
                    self._handle = pvporcupine.create(access_key=self.access_key, keyword_paths=[self.keyword_path])
                else:
                    keywords = list(getattr(pvporcupine, "KEYWORDS", []))
                    kw = self.wake_word if self.wake_word in keywords else keywords[0]
                    self._handle = pvporcupine.create(access_key=self.access_key, keywords=[kw])
        return self._handle

    def detect(self, audio: bytes) -> bool:
        try:
            import numpy as np
        except ImportError:
            return True
        handle = self._load()
        samples = np.frombuffer(bytes(audio), dtype=np.int16)
        frame_len = int(getattr(handle, "frame_length", 512))
        for i in range(0, len(samples), frame_len):
            frame = samples[i:i + frame_len]
            if len(frame) < frame_len:
                break
            if handle.process(frame) >= 0:
                return True
        return False


class EmbeddingWakeDetector:
    """Custom wake-word detector: openWakeWord embeddings + logistic head (.npz).

    Trained by scripts/train_wake.py. Model path resolves from
    <PHRASE>_WAKE_MODEL_PATH or WAKE_MODEL_PATH (a .npz file).
    """

    def __init__(self, wake_word: str = "jarvis", model_path: str | None = None, _model_factory=None):
        import os as _os

        self.wake_word = wake_word
        self.model_path = (model_path or _os.environ.get(f"{wake_word.upper()}_WAKE_MODEL_PATH")
                           or _os.environ.get("WAKE_MODEL_PATH") or f"data/wake_models/{wake_word}.npz")
        self._factory = _model_factory
        self._model = None
        self._coef = None
        self._intercept = 0.0
        self._threshold = 0.5

    def _load(self):
        if self._model is None:
            import numpy as np

            try:
                data = np.load(self.model_path)
            except (OSError, ValueError) as e:
                raise RuntimeError(
                    f"Custom wake model not found at {self.model_path}. Train one: "
                    f"python scripts/train_wake.py --phrase {self.wake_word} --extra piper/wake first "
                    "(uv sync --extra piper --extra wake; python scripts/download_piper_voices.py)"
                ) from e
            self._coef = np.asarray(data["coef"], dtype=np.float64).flatten()
            self._intercept = float(np.asarray(data["intercept"]).flatten()[0])
            self._threshold = float(np.asarray(data["threshold"]).flatten()[0]) if "threshold" in data else 0.5
            if self._factory is not None:
                self._model = self._factory()
            else:
                try:
                    from openwakeword.model import Model  # type: ignore
                    from openwakeword.utils import download_models  # type: ignore

                    try:
                        download_models()
                    except Exception:
                        pass
                    self._model = Model(wakeword_models=["hey_jarvis"], inference_framework="onnx")
                except ImportError as e:
                    raise RuntimeError("openwakeword is not installed. Run: uv sync --extra wake") from e
        return self._model

    def detect(self, audio: bytes) -> bool:
        try:
            import numpy as np
        except ImportError:
            return True
        model = self._load()
        samples = np.frombuffer(bytes(audio), dtype=np.int16)
        try:
            model.reset()
        except Exception:
            pass
        input_size = 16
        try:
            input_size = int(model.model_inputs.get("hey_jarvis", 16))
        except Exception:
            pass
        # Match training conditions: 1s silence pad both sides, skip the
        # first ~1s of windows while the embedding buffer fills. Without
        # this, partial-buffer windows score spuriously (silence fires).
        samples = np.concatenate([np.zeros(16000, dtype=np.int16), samples, np.zeros(16000, dtype=np.int16)])
        best = -1.0
        for chunk_idx, i in enumerate(range(0, len(samples) - 1279, 1280)):
            model.predict(samples[i:i + 1280])
            if chunk_idx < 12:
                continue
            try:
                feat = np.asarray(model.preprocessor.get_features(input_size), dtype=np.float64).flatten()
            except Exception:
                continue
            if len(feat) != len(self._coef):
                continue
            logit = float(feat @ self._coef + self._intercept)
            prob = 1.0 / (1.0 + float(np.exp(-max(-30.0, min(30.0, logit)))))
            best = max(best, prob)
        return best >= self._threshold


def make_detector(kind: str, wake_word: str = "jarvis"):
    kind = (kind or "transcript").lower()
    if kind == "openwakeword":
        return OpenWakeWordDetector(wake_word=wake_word)
    if kind == "porcupine":
        return PorcupineDetector(wake_word=wake_word)
    if kind in ("custom", "embedding"):
        return EmbeddingWakeDetector(wake_word=wake_word)
    return TranscriptWakeGate()
