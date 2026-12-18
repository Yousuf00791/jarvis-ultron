import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from jarvis_ultron.hud import _PAGE
from jarvis_ultron.modes import Mode, PERSONAS


class TestHolographicHud(unittest.TestCase):
    def test_holographic_markers_present(self):
        for marker in (
            "STARK INDUSTRIES",
            "reticle",
            "scanline",
            "aria-live",
            "prefers-reduced-motion",
            "Cascadia Code",
            "JARVIS",
            "FRIDAY",
            "ULTRON",
            "/api/chat",
            "/api/mode",
            "/api/state",
        ):
            self.assertIn(marker, _PAGE)

    def test_old_command_deck_removed(self):
        self.assertNotIn("command-deck", _PAGE)
        self.assertNotIn("conversation", _PAGE.lower())

    def test_persona_colors_match_holographic_palette(self):
        self.assertEqual(PERSONAS[Mode.JARVIS].color, "#5ff2ff")
        self.assertEqual(PERSONAS[Mode.FRIDAY].color, "#ffb545")
        self.assertEqual(PERSONAS[Mode.ULTRON].color, "#ff453a")

    def test_pending_reply_has_a_speaker_node(self):
        self.assertIn("line('working...','SYS','sys')", _PAGE)


if __name__ == "__main__":
    unittest.main()
