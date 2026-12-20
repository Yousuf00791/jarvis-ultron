import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from jarvis_ultron.hud import _PAGE

ROOT = Path(__file__).resolve().parents[1]


class TestHolographicProjection(unittest.TestCase):
    def test_markup(self):
        for marker in ('id="holo"', 'class="holo-stage', 'projector', 'aria-hidden="true"'):
            self.assertIn(marker, _PAGE)

    def test_css(self):
        css = (ROOT / "web" / "input.css").read_text(encoding="utf-8")
        for marker in ('perspective:', 'translateZ(', 'backdrop-filter:', 'holo-glass', '--tiltX'):
            self.assertIn(marker, css)

    def test_js(self):
        js = (ROOT / "web" / "hud.js").read_text(encoding="utf-8")
        for marker in ('--tiltX', '--tiltY', 'holoX', 'holoY'):
            self.assertIn(marker, js)


if __name__ == "__main__":
    unittest.main()
