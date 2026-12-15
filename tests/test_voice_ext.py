import array
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from jarvis_ultron.listen import BargeInSpeaker, ListenLoop, split_sentences
from jarvis_ultron.modes import Mode, PERSONAS
from jarvis_ultron.voice import KokoroTTS
from jarvis_ultron.wake import OpenWakeWordDetector, TranscriptWakeGate


class TestPrintTTS(unittest.TestCase):
    def test_emoji_does_not_crash_on_cp1252_stdout(self):
        import contextlib

        from jarvis_ultron.voice import PrintTTS

        class Cp1252Stdout:
            def __init__(self):
                self.written = []

            def write(self, s):
                s.encode("cp1252")  # raises on emoji like a real cp1252 console
                self.written.append(s)
                return len(s)

            def flush(self):
                pass

        fake = Cp1252Stdout()
        with contextlib.redirect_stdout(fake):
            PrintTTS().speak("hello \U0001f916", PERSONAS[Mode.JARVIS])
        self.assertTrue(any("hello" in w for w in fake.written))


class TestKokoro(unittest.TestCase):
    def test_voices_per_persona(self):
        played = []
        tts = KokoroTTS(
            _pipeline_factory=lambda: (lambda text, voice=None, lang="a": [(None, None, [0.1, 0.2])]),
            _player=lambda chunks: played.append((tts.last_voice, chunks)),
        )
        tts.speak("hello", PERSONAS[Mode.ULTRON])
        self.assertEqual(tts.last_voice, "bm_daniel")
        self.assertEqual(played[0][1], [[0.1, 0.2]])


class FakeProbeListener:
    def __init__(self, levels):
        self.levels = list(levels)

    def probe_rms(self):
        return self.levels.pop(0) if self.levels else 0.0


class FakeTTS:
    def __init__(self):
        self.sent = []

    def speak(self, text, persona):
        self.sent.append(text)


class TestBargeIn(unittest.TestCase):
    def test_split(self):
        self.assertEqual(split_sentences("One. Two? Three!"), ["One.", "Two?", "Three!"])

    def test_interrupts_on_loud_probe(self):
        tts = FakeTTS()
        speaker = BargeInSpeaker(tts, threshold_rms=3000)
        done = speaker.speak("One. Two. Three. Four.", PERSONAS[Mode.JARVIS], FakeProbeListener([0, 99999]))
        self.assertFalse(done)
        self.assertEqual(tts.sent, ["One.", "Two."])


class TestWake(unittest.TestCase):
    def test_transcript_gate_always_true(self):
        self.assertTrue(TranscriptWakeGate().detect(b"anything"))

    def test_openwakeword_fake_model(self):
        class M:
            def predict(self, frame):
                return {"hey_jarvis": 0.9}

        det = OpenWakeWordDetector("jarvis", _model_factory=lambda name: M())
        audio = array.array("h", [0] * 1280).tobytes()
        self.assertTrue(det.detect(audio))

    def test_listen_loop_wake_gate_blocks_stt(self):
        class FakeAssistant:
            persona = PERSONAS[Mode.JARVIS]
            tts = FakeTTS()

            def handle(self, text, speak=True):
                raise AssertionError("should not be called")

        class Gate:
            def detect(self, audio):
                return False

        class Listener:
            def capture(self):
                return b"audio"

        class STT:
            called = False

            def transcribe(self, a):
                STT.called = True
                return "hello"

        loop = ListenLoop(FakeAssistant(), Listener(), STT(), wake_gate=Gate())
        self.assertIsNone(loop.run_once())
        self.assertFalse(STT.called)


if __name__ == "__main__":
    unittest.main()
