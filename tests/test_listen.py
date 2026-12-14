import array
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from jarvis_ultron.app import Assistant
from jarvis_ultron.config import Settings
from jarvis_ultron.listen import ListenLoop, collect_until_silence
from jarvis_ultron.memory import MemoryStore
from jarvis_ultron.modes import Mode
from jarvis_ultron.voice import FasterWhisperSTT

LOUD = array.array("h", [2000] * 480).tobytes()
SILENT = array.array("h", [0] * 480).tobytes()


class TestVad(unittest.TestCase):
    def test_stops_after_silence(self):
        frames = [LOUD] * 3 + [SILENT] * 30 + [LOUD] * 5
        out = collect_until_silence(frames, silence_needed=20)
        self.assertEqual(out, LOUD * 3 + SILENT * 20)

    def test_all_silence_returns_empty(self):
        out = collect_until_silence([SILENT] * 50, silence_needed=20)
        self.assertEqual(out, b"")


class FakeListener:
    def __init__(self, audios):
        self.audios = list(audios)

    def capture(self):
        return self.audios.pop(0)


class FakeSTT:
    def __init__(self, mapping):
        self.mapping = mapping

    def transcribe(self, audio):
        return self.mapping[audio]


class TestListenLoop(unittest.TestCase):
    def test_voice_turn_switches_mode_and_exit_stops(self):
        a = Assistant(settings=Settings(brain="mock", db_path=":memory:"), memory=MemoryStore(":memory:"))
        loop = ListenLoop(
            a,
            FakeListener([b"a", b"b"]),
            FakeSTT({b"a": "Ultron, what time is it", b"b": "exit"}),
        )
        turns = loop.run_forever()
        self.assertEqual(turns, 2)
        self.assertIs(a.mode, Mode.ULTRON)


class TestWhisperSTT(unittest.TestCase):
    def test_joins_segments_with_injected_model(self):
        class FakeModel:
            def transcribe(self, path):
                return [type("S", (), {"text": " hello "})(), type("S", (), {"text": "ultron"})()], None

        stt = FasterWhisperSTT(_model_factory=lambda *a, **k: FakeModel())
        self.assertEqual(stt.transcribe(b"\x00\x00" * 100), "hello ultron")


if __name__ == "__main__":
    unittest.main()
