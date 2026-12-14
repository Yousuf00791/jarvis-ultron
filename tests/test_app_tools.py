import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from jarvis_ultron.app import Assistant
from jarvis_ultron.config import Settings
from jarvis_ultron.memory import MemoryStore
from jarvis_ultron.modes import Mode
from jarvis_ultron.tools import open_app_stub, safe_calc


def make_assistant(mode=Mode.JARVIS):
    return Assistant(
        settings=Settings(brain="mock", db_path=":memory:"),
        memory=MemoryStore(":memory:"),
        mode=mode,
    )


class TestApp(unittest.TestCase):
    def test_wake_word_switches_mode_and_answers(self):
        a = make_assistant()
        reply = a.handle("Ultron, what time is it")
        self.assertIs(a.mode, Mode.ULTRON)
        self.assertTrue(reply)

    def test_mode_command(self):
        a = make_assistant()
        reply = a.handle("/mode friday")
        self.assertIs(a.mode, Mode.FRIDAY)
        self.assertIn("FRIDAY", reply.upper())

    def test_brain_fallback_uses_current_persona(self):
        a = make_assistant(Mode.ULTRON)
        reply = a.handle("say something generic")
        self.assertIs(a.mode, Mode.ULTRON)
        self.assertTrue(reply)

    def test_memory_persists_across_turns(self):
        a = make_assistant()
        a.handle("remember that my name is Yousuf")
        reply = a.handle("what is my name?")
        self.assertIn("Yousuf", reply)


class TestTools(unittest.TestCase):
    def test_safe_calc(self):
        self.assertEqual(safe_calc("2 + 3 * 4"), 14)

    def test_safe_calc_rejects_code(self):
        with self.assertRaises(ValueError):
            safe_calc("__import__('os').system('echo hi')")

    def test_safe_calc_rejects_div_zero(self):
        with self.assertRaises(ValueError):
            safe_calc("1 / 0")

    def test_open_app_needs_approval_by_default(self):
        r = open_app_stub("notepad", allow=False)
        self.assertTrue(r.needs_approval)


if __name__ == "__main__":
    unittest.main()
