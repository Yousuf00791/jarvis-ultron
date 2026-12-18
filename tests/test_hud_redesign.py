import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from jarvis_ultron.hud import _PAGE
from jarvis_ultron.modes import Mode, PERSONAS

STATIC = Path(__file__).resolve().parents[1] / "src" / "jarvis_ultron" / "static"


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
        ):
            self.assertIn(marker, _PAGE)

    def test_old_command_deck_removed(self):
        self.assertNotIn("command-deck", _PAGE)
        self.assertNotIn("conversation", _PAGE.lower())

    def test_persona_colors_match_holographic_palette(self):
        self.assertEqual(PERSONAS[Mode.JARVIS].color, "#5ff2ff")
        self.assertEqual(PERSONAS[Mode.FRIDAY].color, "#ffb545")
        self.assertEqual(PERSONAS[Mode.ULTRON].color, "#ff453a")

    def test_bundled_js_uses_endpoints_and_three(self):
        js = (STATIC / "hud.js").read_text(encoding="utf-8")
        for endpoint in ("/api/chat", "/api/mode", "/api/state", "/api/reminders"):
            self.assertIn(endpoint, js)
        self.assertIn("import * as THREE from './three.module.js'", js)
        self.assertIn("const gsap = window.gsap", js)

    def test_pending_reply_has_a_speaker_node(self):
        js = (STATIC / "hud.js").read_text(encoding="utf-8")
        self.assertIn("line('working...', 'SYS', 'sys')", js)


if __name__ == "__main__":
    unittest.main()
