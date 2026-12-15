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


def make_detector(kind: str, wake_word: str = "jarvis"):
    kind = (kind or "transcript").lower()
    if kind == "openwakeword":
        return OpenWakeWordDetector(wake_word=wake_word)
    if kind == "porcupine":
        return PorcupineDetector(wake_word=wake_word)
    return TranscriptWakeGate()
