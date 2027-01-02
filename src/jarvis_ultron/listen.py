"""Mic capture + voice loop (optional extras: sounddevice + faster-whisper).

Core VAD logic is pure-stdlib and unit-testable without a microphone:
frames are int16 PCM bytes; we stop after `silence_needed` quiet frames.
"""
from __future__ import annotations

import array
import math
from typing import Iterable, Protocol

_EXIT_WORDS = {"exit", "quit", "goodbye", "goodbye jarvis", "goodbye ultron"}


def split_sentences(text: str) -> list[str]:
    import re

    parts = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]
    return parts or ([text.strip()] if text.strip() else [])


class BargeInSpeaker:
    """Speak sentence-by-sentence; stop when the mic hears the user again."""

    def __init__(self, tts, threshold_rms: float = 3000.0):
        self.tts = tts
        self.threshold = threshold_rms

    def speak(self, text: str, persona, listener) -> bool:
        sentences = split_sentences(text)
        for i, sentence in enumerate(sentences):
            if i > 0 and listener is not None and hasattr(listener, "probe_rms"):
                try:
                    if float(listener.probe_rms()) >= self.threshold:
                        print("[barge-in] interrupted")
                        return False
                except Exception:
                    pass
            self.tts.speak(sentence, persona)
        return True


def _rms(frame: bytes) -> float:
    samples = array.array("h")
    usable = len(frame) - (len(frame) % 2)
    samples.frombytes(frame[:usable])
    if not samples:
        return 0.0
    return math.sqrt(sum(s * s for s in samples) / len(samples))


def collect_until_silence(
    frames: Iterable[bytes],
    threshold_rms: float = 500.0,
    silence_needed: int = 20,
    max_frames: int = 1000,
    prespeech_frames: int = 90,
) -> bytes:
    """Collect int16 frames, tolerating pre-speech silence but bounding the turn."""
    out = bytearray()
    silence = 0
    pre_silence = 0
    heard = False
    count = 0
    for frame in frames:
        out += frame
        count += 1
        if _rms(frame) >= threshold_rms:
            heard = True
            silence = 0
        else:
            silence += 1
            if not heard:
                pre_silence += 1
        if heard and silence >= silence_needed:
            break
        if not heard and pre_silence >= prespeech_frames:
            break
        if count >= max_frames:
            break
    return bytes(out) if heard else b""


class Listener(Protocol):
    def capture(self) -> bytes: ...


class MicListener:
    """Microphone capture via sounddevice (16kHz mono int16). Lazy import."""

    def __init__(self, sample_rate: int = 16000, threshold_rms: float = 500.0):
        self.sample_rate = sample_rate
        self.threshold_rms = threshold_rms

    def _frames(self):
        try:
            import sounddevice as sd  # type: ignore
        except ImportError as e:
            raise RuntimeError(
                "sounddevice is not installed. Run: uv sync --extra voice"
            ) from e
        chunk = int(self.sample_rate * 0.03)  # 30ms
        with sd.RawInputStream(samplerate=self.sample_rate, channels=1, dtype="int16", blocksize=chunk) as stream:
            while True:
                data, _overflow = stream.read(chunk)
                yield bytes(data)

    def capture(self) -> bytes:
        return collect_until_silence(self._frames(), threshold_rms=self.threshold_rms)

    def stream_frames(self):
        yield from self._frames()

    def probe_rms(self, seconds: float = 0.12) -> float:
        """Short RMS probe for barge-in detection (opens the mic briefly)."""
        try:
            import sounddevice as sd  # type: ignore
        except ImportError as e:
            raise RuntimeError("sounddevice is not installed. Run: uv sync --extra voice") from e
        n = int(self.sample_rate * seconds)
        data = sd.rec(n, samplerate=self.sample_rate, channels=1, dtype="int16")
        sd.wait()
        return _rms(bytes(data.tobytes()))


def frames_from_wav(path: str, chunk_ms: int = 30, target_rate: int = 16000):
    """Yield int16 PCM frames from a wav file, resampled to 16kHz."""
    import wave as _wave

    with _wave.open(path, "rb") as wf:
        rate = wf.getframerate()
        channels = wf.getnchannels()
        width = wf.getsampwidth()
        raw = wf.readframes(wf.getnframes())
    if width != 2:
        raise RuntimeError(f"only 16-bit PCM wav supported, got sampwidth={width}")
    samples = array.array("h")
    usable = len(raw) - (len(raw) % 2)
    samples.frombytes(raw[:usable])
    if channels > 1:
        samples = array.array("h", [samples[i] for i in range(0, len(samples) - channels + 1, channels)])
    if rate != target_rate and samples:
        n_out = max(1, round(len(samples) * target_rate / rate))
        resampled = array.array("h", bytes(2 * n_out))
        for i in range(n_out):
            pos = i * rate / target_rate
            lo = int(pos)
            hi = min(lo + 1, len(samples) - 1)
            frac = pos - lo
            resampled[i] = int(samples[lo] * (1 - frac) + samples[hi] * frac)
        samples = resampled
    chunk = max(1, target_rate * chunk_ms // 1000)
    for i in range(0, len(samples), chunk):
        yield samples[i:i + chunk].tobytes()


class AudioFileListener:
    """ListenLoop-compatible listener over a wav file (testing / file input)."""

    threshold_rms = 500.0

    def __init__(self, path: str):
        self.path = path

    def stream_frames(self):
        yield from frames_from_wav(self.path)

    def capture(self) -> bytes:
        return collect_until_silence(self.stream_frames(), threshold_rms=self.threshold_rms)

    def probe_rms(self) -> float:
        return 0.0


class StreamingTranscriber:
    """Accumulate frames; emit interim transcripts every ~window of speech."""

    def __init__(self, stt, on_partial=None, window_frames: int = 66, threshold_rms: float = 500.0):
        self.stt = stt
        self.on_partial = on_partial
        self.window_frames = window_frames
        self.threshold = threshold_rms
        self._buffer = bytearray()
        self._since_window = 0
        self.heard = False

    def feed(self, frame: bytes) -> str | None:
        self._buffer += frame
        self._since_window += 1
        if _rms(frame) >= self.threshold:
            self.heard = True
        if self.heard and self._since_window >= self.window_frames:
            self._since_window = 0
            try:
                partial = self.stt.transcribe(bytes(self._buffer))
            except Exception:
                return None
            if partial and self.on_partial is not None:
                self.on_partial(partial)
            return partial or None
        return None

    def finish(self) -> bytes:
        return bytes(self._buffer) if self.heard else b""


class ListenLoop:
    """capture -> (wake gate) -> transcribe -> assistant.handle, until exit."""

    def __init__(self, assistant, listener: Listener, stt, barge_in: bool = False, wake_gate=None,
                 scheduler=None, stream: bool = False, on_partial=None):
        self.assistant = assistant
        self.listener = listener
        self.stt = stt
        self.barge_in = barge_in
        self.wake_gate = wake_gate
        self.scheduler = scheduler  # callable() run before each capture (e.g. Assistant.check_jobs)
        self.stream = stream
        self.on_partial = on_partial
        self.last_reply = ""

    def _process_text(self, text: str) -> str | None:
        self.last_reply = ""
        if not text or not text.strip():
            return None
        if text.strip().lower().strip(".!") in _EXIT_WORDS:
            self.last_reply = "Goodbye."
            self.assistant.tts.speak("Goodbye.", self.assistant.persona)
            return "exit"
        if self.barge_in:
            reply = self.assistant.handle(text, speak=False)
            BargeInSpeaker(self.assistant.tts).speak(reply, self.assistant.persona, self.listener)
        else:
            reply = self.assistant.handle(text)
        self.last_reply = reply
        return text

    def _capture_streaming(self) -> bytes:
        threshold = float(getattr(self.listener, "threshold_rms", 500.0))
        def forward(text):
            if self.on_partial is not None:
                self.on_partial(text)
            if hasattr(self.assistant, "on_partial"):
                self.assistant.on_partial(text)

        transcriber = StreamingTranscriber(self.stt, on_partial=forward, threshold_rms=threshold)
        cancel = getattr(self.assistant, "_cancel_mic", None)
        frames = self.listener.stream_frames() if hasattr(self.listener, "stream_frames") else [self.listener.capture()]
        silence = 0
        pre_silence = 0
        count = 0
        try:
            for frame in frames:
                if cancel is not None and cancel.is_set():
                    break
                transcriber.feed(frame)
                count += 1
                if _rms(frame) >= threshold:
                    silence = 0
                else:
                    silence += 1
                    if not transcriber.heard:
                        pre_silence += 1
                if transcriber.heard and silence >= 20:
                    break
                if not transcriber.heard and pre_silence >= 90:
                    break
                if count >= 1000:
                    break
        finally:
            if hasattr(frames, "close"):
                frames.close()
        return transcriber.finish()

    def run_once(self, bypass_wake: bool = False) -> str | None:
        cancel = getattr(self.assistant, "_cancel_mic", None)
        if cancel is not None:
            cancel.clear()
        self.assistant.activity = "listening"
        self.assistant._last_partial = ""
        try:
            audio = self._capture_streaming() if self.stream else self.listener.capture()
            if cancel is not None and cancel.is_set():
                return None
            if not audio:
                return None
            if self.wake_gate is not None and not bypass_wake and not self.wake_gate.detect(audio):
                return None
            text = self.stt.transcribe(audio)
            return self._process_text(text)
        finally:
            self.assistant.activity = "idle"

    def run_forever(self, max_turns: int = 0) -> int:
        turns = 0
        utterances = 0
        print("Listening... say an exit word to stop. Ctrl+C also stops.")
        while max_turns == 0 or turns < max_turns:
            if self.scheduler is not None:
                try:
                    self.scheduler()
                except Exception as e:
                    print(f"[scheduler] {e}")
            try:
                result = self.run_once()
            except KeyboardInterrupt:
                print()
                break
            turns += 1
            if result == "exit":
                break
            # Silence / rejected wake words return None; only count real
            # processed utterances toward the compaction cadence.
            if result is not None:
                utterances += 1
                if utterances % 10 == 0:
                    try:
                        self.assistant.maybe_compact()
                    except Exception:
                        pass
        return turns
