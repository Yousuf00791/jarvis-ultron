import array
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from jarvis_ultron.hud import _PAGE
from jarvis_ultron.listen import ListenLoop, collect_until_silence

ROOT = Path(__file__).resolve().parents[1]
LOUD = array.array("h", [2000] * 480).tobytes()
SILENT = array.array("h", [0] * 480).tobytes()


class FakeSTT:
    def transcribe(self, audio):
        return "hello" if audio else ""


class Gate:
    def detect(self, audio):
        return False


class Listener:
    threshold_rms = 500.0

    def __init__(self, frames):
        self.frames = list(frames)

    def capture(self):
        return collect_until_silence(self.frames, threshold_rms=self.threshold_rms)

    def stream_frames(self):
        yield from self.frames


class AssistantStub:
    activity = "idle"
    _last_partial = ""

    def on_partial(self, text):
        pass

    def handle(self, text, speak=True):
        return "reply"


class TestPreSpeechSilence(unittest.TestCase):
    def test_pre_speech_silence_is_tolerated(self):
        frames = [SILENT] * 5 + [LOUD] * 4 + [SILENT] * 25
        out = collect_until_silence(frames, threshold_rms=500.0)
        self.assertTrue(len(out) > 0)

    def test_streaming_pre_speech_silence_is_tolerated(self):
        frames = [SILENT] * 5 + [LOUD] * 4 + [SILENT] * 25
        a = AssistantStub()
        loop = ListenLoop(a, Listener(frames), FakeSTT(), stream=True, wake_gate=Gate())
        self.assertEqual(loop.run_once(bypass_wake=True), "hello")


class TestReliabilityCode(unittest.TestCase):
    def test_markup_hooks(self):
        for marker in ('<main class="conversation', 'aria-label="MIC — activate to listen"',
                       'id="bg" aria-hidden="true"', 'class="skip-link'):
            self.assertIn(marker, _PAGE)

    def test_js_hooks(self):
        js = (ROOT / "web" / "hud.js").read_text(encoding="utf-8")
        for marker in ('e.detail', 'partialSeq', 'aria-pressed', '120000'):
            self.assertIn(marker, js)
        app = (ROOT / "src" / "jarvis_ultron" / "app.py").read_text(encoding="utf-8")
        self.assertIn("bypass_wake=True", app)

    def test_css_hooks(self):
        css = (ROOT / "web" / "input.css").read_text(encoding="utf-8")
        for marker in ('color-mix(in srgb, var(--c)', '@media (max-width:700px)', 'standby'):
            self.assertIn(marker, css)


if __name__ == "__main__":
    unittest.main()
