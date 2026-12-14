import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from jarvis_ultron.modes import Mode, PERSONAS, parse_mode, strip_wake_word


class TestModes(unittest.TestCase):
    def test_three_modes_exist(self):
        self.assertEqual({m.value for m in Mode}, {"jarvis", "friday", "ultron"})

    def test_each_persona_is_distinct(self):
        greetings = {p.greeting for p in PERSONAS.values()}
        colors = {p.color for p in PERSONAS.values()}
        prompts = {p.system_prompt for p in PERSONAS.values()}
        self.assertEqual(len(greetings), 3)
        self.assertEqual(len(colors), 3)
        self.assertEqual(len(prompts), 3)

    def test_ultron_is_slowest_voice(self):
        rates = {m: p.voice_rate for m, p in PERSONAS.items()}
        self.assertLess(rates[Mode.ULTRON], rates[Mode.JARVIS])
        self.assertLess(rates[Mode.JARVIS], rates[Mode.FRIDAY])

    def test_parse_mode_fuzzy(self):
        self.assertIs(parse_mode("switch to Ultron"), Mode.ULTRON)
        self.assertIs(parse_mode("become friday"), Mode.FRIDAY)
        self.assertIs(parse_mode("JARVIS mode"), Mode.JARVIS)
        self.assertIsNone(parse_mode("what time is it"))

    def test_strip_wake_word(self):
        text, mode = strip_wake_word("Ultron, what time is it")
        self.assertEqual(text, "what time is it")
        self.assertIs(mode, Mode.ULTRON)


if __name__ == "__main__":
    unittest.main()
