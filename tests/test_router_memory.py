import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from jarvis_ultron.memory import MemoryStore
from jarvis_ultron.modes import Mode
from jarvis_ultron.router import route


class TestRouter(unittest.TestCase):
    def setUp(self):
        self.mem = MemoryStore(":memory:")

    def test_time_is_instant_local(self):
        r = route("what time is it", memory=self.mem, current_mode=Mode.JARVIS)
        self.assertTrue(r.handled)
        self.assertEqual(r.intent, "time")

    def test_mode_switch(self):
        r = route("switch to ultron", memory=self.mem, current_mode=Mode.JARVIS)
        self.assertTrue(r.handled)
        self.assertIs(r.switch_mode, Mode.ULTRON)

    def test_remember_and_recall(self):
        r = route("remember that my name is Yousuf", memory=self.mem, current_mode=Mode.JARVIS)
        self.assertTrue(r.handled)
        r2 = route("what is my name", memory=self.mem, current_mode=Mode.JARVIS)
        self.assertIn("Yousuf", r2.text)

    def test_what_do_you_remember(self):
        route("remember that my city is Dubai", memory=self.mem, current_mode=Mode.ULTRON)
        r = route("what do you remember", memory=self.mem, current_mode=Mode.ULTRON)
        self.assertIn("Dubai", r.text)

    def test_calc(self):
        r = route("what is 25 times 4", memory=self.mem, current_mode=Mode.FRIDAY)
        self.assertTrue(r.handled)
        self.assertIn("100", r.text)

    def test_unknown_falls_through_to_brain(self):
        r = route("explain quantum entanglement in one line", memory=self.mem, current_mode=Mode.JARVIS)
        self.assertFalse(r.handled)


if __name__ == "__main__":
    unittest.main()
