from __future__ import annotations

from .modes import Persona


class PrintTTS:
    """Default TTS: prints instead of speaking. Always works, zero deps."""

    def __init__(self):
        self.last_text: str = ""

    def speak(self, text: str, persona: Persona) -> None:
        self.last_text = text
        print(f"[{persona.display}] {text}")


class Pyttsx3TTS:
    """Real offline TTS when pyttsx3 is installed (pip install pyttsx3).

    Falls back to PrintTTS automatically if the import fails.
    """

    def __init__(self):
        try:
            import pyttsx3  # type: ignore

            self._engine = pyttsx3.init()
            self._fallback: PrintTTS | None = None
        except Exception:
            self._engine = None
            self._fallback = PrintTTS()

    def speak(self, text: str, persona: Persona) -> None:
        if self._fallback is not None:
            self._fallback.speak(text, persona)
            return
        self._engine.setProperty("rate", persona.voice_rate)
        self._engine.say(text)
        self._engine.runAndWait()


def make_tts(speak: bool):
    return Pyttsx3TTS() if speak else PrintTTS()


class TextSTT:
    """Text passthrough STT (used by tests / REPL). Mic STT is FasterWhisperSTT."""

    def transcribe(self, text: str) -> str:
        return text.strip()


class FasterWhisperSTT:
    """Offline STT via faster-whisper. Lazy import; model downloads on first use.

    Accepts int16 PCM bytes @16kHz (from MicListener), a wav path, or an
    ndarray. `_model_factory` is injectable for tests.
    """

    def __init__(self, model_size: str = "base", device: str = "cpu", compute_type: str = "int8", _model_factory=None):
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self._model_factory = _model_factory
        self._model = None

    def _load(self):
        if self._model is None:
            if self._model_factory is not None:
                self._model = self._model_factory(self.model_size, device=self.device, compute_type=self.compute_type)
            else:
                try:
                    from faster_whisper import WhisperModel  # type: ignore
                except ImportError as e:
                    raise RuntimeError(
                        "faster-whisper is not installed. Run: uv sync --extra voice"
                    ) from e
                self._model = WhisperModel(self.model_size, device=self.device, compute_type=self.compute_type)
        return self._model

    def transcribe(self, audio) -> str:
        # Bytes (16kHz int16 PCM from MicListener) go to Whisper as a numpy
        # array, NOT a wav file: faster-whisper's file path goes through
        # PyAV's av.open(metadata_errors=...), which mismatched PyAV builds
        # reject. The ndarray path bypasses PyAV entirely.
        try:
            import numpy as np

            if isinstance(audio, (bytes, bytearray)):
                samples = np.frombuffer(bytes(audio), dtype=np.int16).astype(np.float32) / 32768.0
            elif isinstance(audio, str) and audio.lower().endswith(".wav"):
                # Decode wav ourselves (stdlib wave + linear resample to 16k)
                # to stay off faster-whisper's PyAV file-open path entirely.
                import wave as _wave

                with _wave.open(audio, "rb") as wf:
                    rate = wf.getframerate()
                    frames = wf.readframes(wf.getnframes())
                    channels = wf.getnchannels()
                    width = wf.getsampwidth()
                if width != 2:
                    raise RuntimeError(f"only 16-bit PCM wav supported, got sampwidth={width}")
                data = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
                if channels > 1:
                    data = data.reshape(-1, channels).mean(axis=1)
                if rate != 16000 and len(data) > 1:
                    n_new = int(len(data) * 16000 / rate)
                    data = np.interp(np.linspace(0, len(data) - 1, n_new), np.arange(len(data)), data).astype(np.float32)
                samples = data
            else:
                samples = audio  # ndarray or other path: pass through
            segments, _info = self._load().transcribe(samples)
            return " ".join(seg.text.strip() for seg in segments).strip()
        except RuntimeError:
            raise
        except Exception as e:
            raise RuntimeError(
                f"faster-whisper transcription failed ({type(e).__name__}: {e}). "
                "Try reinstalling voice extras: uv sync --extra voice"
            ) from e
