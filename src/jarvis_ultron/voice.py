from __future__ import annotations

from .modes import Persona


class PrintTTS:
    """Default TTS: prints instead of speaking. Always works, zero deps."""

    def __init__(self):
        self.last_text: str = ""

    def speak(self, text: str, persona: Persona) -> None:
        self.last_text = text
        line = f"[{persona.display}] {text}"
        try:
            print(line)
        except UnicodeEncodeError:  # e.g. cp1252 console + emoji in model reply
            print(line.encode("ascii", "replace").decode("ascii"))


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


class KokoroTTS:
    """Neural TTS via Kokoro (optional `kokoro` extra, heavy: torch).

    Voice per persona: JARVIS bm_george, FRIDAY af_heart, ULTRON bm_daniel.
    `_pipeline_factory` injectable for tests. Playback via sounddevice.
    """

    def __init__(self, _pipeline_factory=None, _player=None):
        self._factory = _pipeline_factory
        self._player = _player
        self._pipeline = None
        self.last_voice: str = ""
        self.last_text: str = ""

    def _load(self):
        if self._pipeline is None:
            if self._factory is not None:
                self._pipeline = self._factory()
            else:
                try:
                    from kokoro import KPipeline  # type: ignore
                except ImportError as e:
                    raise RuntimeError(
                        "kokoro is not installed. Run: uv sync --extra kokoro (large: pulls torch)"
                    ) from e
                self._pipeline = KPipeline(lang_code="a")
        return self._pipeline

    def speak(self, text: str, persona: Persona) -> None:
        self.last_text = text
        self.last_voice = persona.kokoro_voice
        pipeline = self._load()
        chunks = []
        for _graphemes, _phonemes, audio in pipeline(text, voice=persona.kokoro_voice, lang="a"):
            chunks.append(audio)
        if self._player is not None:
            self._player(chunks)
            return
        try:
            import sounddevice as sd  # type: ignore
        except ImportError as e:
            raise RuntimeError("sounddevice is not installed. Run: uv sync --extra voice") from e
        for chunk in chunks:
            sd.play(chunk, samplerate=24000)
            sd.wait()


class PiperTTS:
    """Local neural TTS via Piper (onnxruntime, `--extra piper`).

    Voice models live in voices_dir (download: scripts/download_piper_voices.py).
    `_loader(model_path, config_path) -> voice` injectable for tests; the
    voice object needs `.config.sample_rate` and `.synthesize(text, wav_wave)`.
    """

    def __init__(self, voices_dir: str = "data/piper", _loader=None, _player=None):
        self.voices_dir = voices_dir
        self._loader = _loader
        self._player = _player
        self._voices: dict[str, object] = {}
        self.last_text: str = ""

    def _model_path(self, persona: Persona) -> str:
        import os

        return os.path.join(self.voices_dir, persona.piper_voice_file)

    def _load(self, persona: Persona):
        if persona.mode not in self._voices:
            import os

            model_path = self._model_path(persona)
            config_path = model_path + ".json"
            if self._loader is None and not (os.path.exists(model_path) and os.path.exists(config_path)):
                raise RuntimeError(
                    f"Piper voice missing: {model_path}. Run: python scripts/download_piper_voices.py"
                )
            if self._loader is not None:
                self._voices[persona.mode] = self._loader(model_path, config_path)
            else:
                try:
                    from piper import PiperVoice  # type: ignore
                except ImportError as e:
                    raise RuntimeError("piper-tts is not installed. Run: uv sync --extra piper") from e
                self._voices[persona.mode] = PiperVoice.load(model_path, config_path)
        return self._voices[persona.mode]

    def synthesize_wav(self, text: str, persona: Persona) -> bytes:
        import io
        import wave as _wave

        self.last_text = text
        voice = self._load(persona)
        rate = int(getattr(getattr(voice, "config", None), "sample_rate", 22050))

        # piper-tts >= 1.9 API: synthesize(text, syn_config=...) -> Iterator[AudioChunk]
        try:
            try:
                from piper_tts.config import SynthesisConfig  # type: ignore
            except ImportError:
                from piper.config import SynthesisConfig  # type: ignore

            cfg = SynthesisConfig(length_scale=persona.piper_length_scale)
            chunks = list(voice.synthesize(text, syn_config=cfg))
            if chunks and hasattr(chunks[0], "audio_int16_array"):
                frames = b"".join(bytes(c.audio_int16_array.tobytes()) for c in chunks)
                rate = int(getattr(chunks[0], "sample_rate", rate))
                buf = io.BytesIO()
                with _wave.open(buf, "wb") as wf:
                    wf.setnchannels(1)
                    wf.setsampwidth(2)
                    wf.setframerate(rate)
                    wf.writeframes(frames)
                return buf.getvalue()
        except Exception:
            pass  # fall through to the older wave-writer API

        # piper-tts < 1.9 API: synthesize(text, wav_wave)
        buf = io.BytesIO()
        with _wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(rate)
            voice.synthesize(text, wf)
        return buf.getvalue()

    def speak(self, text: str, persona: Persona) -> None:
        data = self.synthesize_wav(text, persona)
        if self._player is not None:
            self._player(data)
            return
        import wave as _wave

        with _wave.open(__import__("io").BytesIO(data), "rb") as wf:
            rate = wf.getframerate()
            frames = wf.readframes(wf.getnframes())
        try:
            import sounddevice as sd  # type: ignore
            import numpy as np
        except ImportError as e:
            raise RuntimeError("sounddevice/numpy not installed. Run: uv sync --extra voice") from e
        sd.play(np.frombuffer(frames, dtype=np.int16), samplerate=rate)
        sd.wait()


def make_tts(speak: bool = False, engine: str = "print", piper_dir: str = "data/piper"):
    if engine == "kokoro":
        return KokoroTTS()
    if engine == "piper":
        return PiperTTS(voices_dir=piper_dir)
    if engine == "pyttsx3" or speak:
        return Pyttsx3TTS()
    return PrintTTS()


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
