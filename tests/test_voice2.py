import array
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from jarvis_ultron.app import Assistant
from jarvis_ultron.config import Settings
from jarvis_ultron.listen import ListenLoop, StreamingTranscriber
from jarvis_ultron.memory import MemoryStore
from jarvis_ultron.modes import Mode, PERSONAS
from jarvis_ultron.telegram import TelegramBot
from jarvis_ultron.voice import PiperTTS
from jarvis_ultron.wake import OpenWakeWordDetector

LOUD = array.array("h", [2000] * 480).tobytes()
SILENT = array.array("h", [0] * 480).tobytes()


class TestPiper(unittest.TestCase):
    def test_fake_voice_synthesizes_and_plays(self):
        played = []

        class FakeVoice:
            config = SimpleNamespace(sample_rate=22050)

            def synthesize(self, text, wf, syn_config=None):
                wf.writeframes(b"\x01\x00" * 2205)  # 0.1s

        tts = PiperTTS(voices_dir="/nonexistent", _loader=lambda m, c: FakeVoice(),
                       _player=lambda data: played.append(data))
        tts.speak("at your service", PERSONAS[Mode.ULTRON])
        self.assertEqual(len(played), 1)
        self.assertTrue(played[0].startswith(b"RIFF"))

    def test_missing_model_raises_setup_hint(self):
        tts = PiperTTS(voices_dir="/nonexistent/jarvis-test")
        with self.assertRaises(RuntimeError):
            tts.speak("hi", PERSONAS[Mode.JARVIS])


class TestStreaming(unittest.TestCase):
    def test_partial_then_final(self):
        partials = []
        calls = {"n": 0}

        class STT:
            def transcribe(self, audio):
                calls["n"] += 1
                return "Ultron what time is it" if calls["n"] > 1 else "ultron what"

        tr = StreamingTranscriber(STT(), on_partial=partials.append, window_frames=3)
        for _ in range(3):
            tr.feed(LOUD)
        self.assertEqual(partials, ["ultron what"])
        self.assertTrue(tr.finish())

    def test_listen_loop_stream_switches_mode(self):
        a = Assistant(settings=Settings(brain="mock", db_path=":memory:"), memory=MemoryStore(":memory:"))

        class Listener:
            threshold_rms = 500.0

            def stream_frames(self):
                yield from [LOUD] * 3 + [SILENT] * 25

            def capture(self):
                return LOUD

        class STT:
            def transcribe(self, audio):
                return "Ultron, what time is it"

        loop = ListenLoop(a, Listener(), STT(), stream=True, on_partial=lambda t: None)
        result = loop.run_once()
        self.assertIsNotNone(result)
        self.assertIs(a.mode, Mode.ULTRON)


class TestWakeCustomPath(unittest.TestCase):
    def test_env_model_path_passed_to_factory(self):
        seen = {}

        class M:
            def predict(self, frame):
                return {"custom": 0.0}

        import os
        from unittest.mock import patch

        with patch.dict(os.environ, {"JARVIS_WAKE_MODEL_PATH": "/tmp/custom.onnx"}):
            det = OpenWakeWordDetector("jarvis", _model_factory=lambda name: seen.update(name=name) or M())
            det.detect(array.array("h", [0] * 1280).tobytes())
        self.assertEqual(seen["name"], "/tmp/custom.onnx")


class _Resp:
    def __init__(self, payload: bytes):
        self._p = payload

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return self._p


class TestTelegramVoiceReply(unittest.TestCase):
    def test_voice_update_answers_with_audio(self):
        seen_urls = []

        def opener(req, timeout=60):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            seen_urls.append(url)
            if url.endswith("/getUpdates"):
                return _Resp(json.dumps({"result": [{"update_id": 1, "message": {"chat": {"id": 42}, "voice": {"file_id": "f1"}}}]}).encode())
            if "/getFile" in url:
                return _Resp(json.dumps({"result": {"file_path": "voice/file.ogg"}}).encode())
            if "api.telegram.org/file/" in url:
                return _Resp(b"ogg-bytes")
            return _Resp(json.dumps({"ok": True, "result": {}}).encode())

        class FakeSTT:
            def transcribe(self, audio):
                return "hello"

        a = Assistant(settings=Settings(brain="mock", db_path=":memory:"), memory=MemoryStore(":memory:"))
        bot = TelegramBot("TOKEN", a, stt=FakeSTT(), allowed_chat=42, opener=opener,
                          converter=lambda s, d: Path(d).write_bytes(b"wav"),
                          tts_wav_fn=lambda text, persona: b"RIFFfake")
        self.assertEqual(bot.poll_cycle(), 1)
        self.assertTrue(any(u.endswith("/sendAudio") for u in seen_urls), seen_urls)


if __name__ == "__main__":
    unittest.main()
