import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from jarvis_ultron.hud import _PAGE

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


class TestCinematicBridge(unittest.TestCase):
    def test_page_has_bridge_structure(self):
        for marker in (
            "STARK INDUSTRIES",
            "BOOT",
            "scene",
            "waveform",
            "telemetry",
            "reticle",
            "aria-live",
            "prefers-reduced-motion",
            "/static/app.css",
            "/static/hud.js",
        ):
            self.assertIn(marker, _PAGE)

    def test_js_has_state_choreography(self):
        js = (WEB / "hud.js").read_text(encoding="utf-8")
        for marker in ("requestAnimationFrame", "gsap.timeline", "setState", "telemetry", "parallax"):
            self.assertIn(marker, js)

    def test_css_has_motion_keyframes(self):
        css = (WEB / "input.css").read_text(encoding="utf-8")
        for marker in ("@keyframes radarSweep", "backdrop-filter", "waveBar", "@keyframes boot", "glass"):
            self.assertIn(marker, css)


if __name__ == "__main__":
    unittest.main()
