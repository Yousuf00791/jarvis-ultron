import array
import json
import sys
import tempfile
import unittest
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from jarvis_ultron.actions import BrowserSession, ToolContext, build_registry
from jarvis_ultron.app import Assistant
from jarvis_ultron.config import Settings
from jarvis_ultron.embeddings import HashEmbedder
from jarvis_ultron.listen import AudioFileListener, frames_from_wav
from jarvis_ultron.memory import MemoryStore
from jarvis_ultron.modes import Mode


def make(brain=None, mem=None, mode=Mode.JARVIS, **ctx_kw):
    mem = mem or MemoryStore(":memory:")
    settings = Settings(brain="mock", db_path=":memory:", allow_actions=True)
    ctx = ToolContext(settings=settings, memory=mem, brain=brain, **ctx_kw)
    a = Assistant(settings=settings, brain=brain, memory=mem, mode=mode, registry=build_registry(ctx))
    return a, mem


class TestRelevantContext(unittest.TestCase):
    def test_semantic_relevance_picks_city(self):
        a, mem = make()
        mem.remember("city", "Dubai")
        mem.remember("food", "sushi")
        mem.remember("name", "Yousuf")
        ctx_text = mem.relevant_context("where does the user live geographically", HashEmbedder())
        self.assertIn("Dubai", ctx_text)


class TestTriplesChat(unittest.TestCase):
    def test_possessive_triple_and_recall(self):
        a, mem = make()
        reply = a.handle("Anna is Alex's sister")
        self.assertIn("Anna", reply)
        reply2 = a.handle("who is Alex?")
        self.assertIn("sister", reply2)
        self.assertIn("Anna", reply2)


class TestCompaction(unittest.TestCase):
    def test_compacts_after_threshold(self):
        class FakeBrain:
            def complete(self, system, user, mode):
                return "SUMMARY-FACTS"

        a, mem = make(brain=FakeBrain())
        for i in range(25):
            mem.log("user", f"message {i}", "jarvis")
        self.assertTrue(a.maybe_compact())
        self.assertEqual(mem.recall("summary"), "SUMMARY-FACTS")
        self.assertFalse(a.maybe_compact(threshold=100))


class TestPlanner(unittest.TestCase):
    def test_plan_executes_steps(self):
        launched = []

        class FakeBrain:
            def complete(self, system, user, mode):
                if "JSON list" in system:
                    return '[{"tool": "open_app", "args": {"app": "notepad"}}, {"tool": "system_info", "args": {}}]'
                return "direct"

        a, _ = make(brain=FakeBrain(), mode=Mode.FRIDAY, launch_app=lambda app: launched.append(app) or "Opening notepad.")
        reply = a.handle("plan and do: open notepad and check system info")
        self.assertIn("Plan (2 steps)", reply)
        self.assertEqual(launched, ["notepad"])
        self.assertIn("Windows", reply)

    def test_extract_steps_fenced(self):
        from jarvis_ultron.planner import extract_steps

        self.assertEqual(extract_steps('```json\n[{"tool": "weather", "args": {"city": "Dubai"}}]\n```'),
                         [{"tool": "weather", "args": {"city": "Dubai"}}])


class TestBrowserSession(unittest.TestCase):
    def test_goto_click_fill_snapshot_fake(self):
        calls = []

        class Page:
            url = "about:blank"

            def goto(self, url, timeout=None):
                self.url = url
                calls.append(("goto", url))

            def title(self):
                return "Example"

            def get_by_text(self, text, exact=False):
                calls.append(("click_text", text))

                class Loc:
                    first = None

                    def click(self, timeout=None):
                        calls.append(("click", text))

                loc = Loc()
                loc.first = loc
                return loc

            def wait_for_load_state(self, timeout=None):
                pass

            def fill(self, selector, text, timeout=None):
                calls.append(("fill", selector, text))

            def inner_text(self, sel):
                return "body-content"

            def screenshot(self, path):
                Path(path).write_bytes(b"\x89PNG")
                calls.append(("shot", path))

        page = Page()

        class Browser:
            def new_page(self):
                return page

            def close(self):
                pass

        class PW:
            class chromium:
                @staticmethod
                def launch(headless=True, **kw):
                    return Browser()

        class Ctx:
            def __enter__(self):
                return PW()

            def __exit__(self, *a):
                return False

        s = BrowserSession(_factory=lambda: Ctx())
        self.assertIn("Example", s.goto("https://example.com"))
        self.assertIn("Clicked", s.click_text("More information"))
        s.fill("#q", "hello")
        self.assertIn("body-content", s.content())
        self.assertTrue(Path(s.screenshot()).exists())
        s.close()


class TestEmbeddingWake(unittest.TestCase):
    def test_padded_detector_with_fake_model(self):
        import numpy as np

        from jarvis_ultron.wake import EmbeddingWakeDetector

        class FakePre:
            def get_features(self, n):
                return np.zeros(1536)

        class FakeModel:
            model_inputs = {"hey_jarvis": 16}
            preprocessor = FakePre()

            def reset(self):
                pass

            def predict(self, x):
                return {}

        with tempfile.TemporaryDirectory() as td:
            path = str(Path(td) / "m.npz")
            np.savez(path, coef=np.zeros(1536, dtype=np.float32), intercept=np.float32(-10.0), threshold=np.float32(0.5))
            det = EmbeddingWakeDetector(wake_word="ultron", model_path=path, _model_factory=lambda: FakeModel())
            self.assertFalse(det.detect(b"\x00\x00" * 8000))
            np.savez(path, coef=np.ones(1536, dtype=np.float32), intercept=np.float32(0.0), threshold=np.float32(0.5))
            det2 = EmbeddingWakeDetector(wake_word="ultron", model_path=path, _model_factory=lambda: FakeModel())
            self.assertTrue(det2.detect(b"\x01\x00" * 16000))


class TestAudioFile(unittest.TestCase):
    def _write_wav(self, path, samples, rate=22050):
        with wave.open(path, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(rate)
            wf.writeframes(array.array("h", samples).tobytes())

    def test_frames_resampled_and_capture(self):
        with tempfile.TemporaryDirectory() as td:
            p = str(Path(td) / "tone.wav")
            self._write_wav(p, [2000] * 22050)  # 1s @22050 -> 16000 samples @16k
            frames = list(frames_from_wav(p))
            total = sum(len(f) // 2 for f in frames)
            self.assertAlmostEqual(total, 16000, delta=600)
            captured = AudioFileListener(p).capture()
            self.assertTrue(len(captured) > 10000)

    def test_silence_captures_empty(self):
        with tempfile.TemporaryDirectory() as td:
            p = str(Path(td) / "silence.wav")
            self._write_wav(p, [0] * 16000, rate=16000)
            self.assertEqual(AudioFileListener(p).capture(), b"")


if __name__ == "__main__":
    unittest.main()
