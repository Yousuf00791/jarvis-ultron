"""Mic capture + voice loop (optional extras: sounddevice + faster-whisper).

Core VAD logic is pure-stdlib and unit-testable without a microphone:
frames are int16 PCM bytes; we stop after `silence_needed` quiet frames.
"""
from __future__ import annotations

import array
import math
from typing import Iterable, Protocol

_EXIT_WORDS = {"exit", "quit", "goodbye", "goodbye jarvis", "goodbye ultron"}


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
) -> bytes:
    """Collect int16 frames until `silence_needed` quiet frames follow speech."""
    out = bytearray()
    silence = 0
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
            if silence >= silence_needed:
                break
        if count >= max_frames:
            break
        if not heard and silence >= silence_needed:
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


class ListenLoop:
    """capture -> transcribe -> assistant.handle, until exit word / max turns."""

    def __init__(self, assistant, listener: Listener, stt):
        self.assistant = assistant
        self.listener = listener
        self.stt = stt

    def run_once(self) -> str | None:
        audio = self.listener.capture()
        if not audio:
            return None
        text = self.stt.transcribe(audio)
        if not text or not text.strip():
            return None
        if text.strip().lower().strip(".!") in _EXIT_WORDS:
            self.assistant.tts.speak("Goodbye.", self.assistant.persona)
            return "exit"
        self.assistant.handle(text)
        return text

    def run_forever(self, max_turns: int = 0) -> int:
        turns = 0
        print("Listening... say an exit word to stop. Ctrl+C also stops.")
        while max_turns == 0 or turns < max_turns:
            try:
                result = self.run_once()
            except KeyboardInterrupt:
                print()
                break
            turns += 1
            if result == "exit":
                break
        return turns
