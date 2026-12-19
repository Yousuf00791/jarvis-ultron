import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from jarvis_ultron.hud import _PAGE

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


class TestP0Fixes(unittest.TestCase):
    def test_markup_fixes(self):
        for marker in (
            "<header",
            'class="conversation',
            'aria-label=',
            'role="status"',
            'aria-live="polite"',
            'tabindex="0"',
            'aria-hidden="true"',
        ):
            self.assertIn(marker, _PAGE)

    def test_js_fixes(self):
        js = (WEB / "hud.js").read_text(encoding="utf-8")
        for marker in (
            "AbortController",
            "gl_FragColor = vec4(r, g, b, a)",
            "getShaderColorFromString(hex)",
            "classList.remove('state-idle'",
            "hasGsap",
            "setTimeout",
            "killTweensOf",
        ):
            self.assertIn(marker, js)

    def test_css_fixes(self):
        css = (WEB / "input.css").read_text(encoding="utf-8")
        for marker in ("overflow-y:auto", "white-space:normal", ".in input:focus-visible", "backdrop-filter"):
            self.assertIn(marker, css)


if __name__ == "__main__":
    unittest.main()
