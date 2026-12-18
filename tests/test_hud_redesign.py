import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from jarvis_ultron.hud import _PAGE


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


if __name__ == "__main__":
    unittest.main()
