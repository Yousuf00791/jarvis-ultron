import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from jarvis_ultron.hud import _PAGE

ROOT = Path(__file__).resolve().parents[1]


class TestHolographicProjection(unittest.TestCase):
    def test_markup(self):
        for marker in ('id="holo"', 'class="holo-stage', 'projector', 'aria-hidden="true"',
                       'class="beam beam-a"', 'class="beam beam-b"', 'scan-plane', 'glitch-band',
                       'class="orb-base"', 'class="orbit-caption"', 'id="orbName"', 'id="orbTag"'):
            self.assertIn(marker, _PAGE)
        self.assertIn('<main class="conversation"', _PAGE)
        self.assertNotIn('class="conversation hud-glass holo-glass"', _PAGE)

    def test_css(self):
        css = (ROOT / "web" / "input.css").read_text(encoding="utf-8")
        for marker in ('perspective:', 'translateZ(', 'backdrop-filter:', 'holo-glass', '--tiltX',
                       'conic-gradient(', 'beamSway', 'scanSweep', 'glitchSweep', 'chromaJump',
                       'materialize', 'projecting', 'refractSheen',
                       '#holo.glitch .glitch-band'):
            self.assertIn(marker, css)

    def test_js(self):
        js = (ROOT / "web" / "hud.js").read_text(encoding="utf-8")
        for marker in ('--tiltX', '--tiltY', 'holoX', 'holoY',
                       "classList.add('projecting')", "classList.add('glitch')", 'glitchTimer'):
            self.assertIn(marker, js)

    def test_reduced_motion_guards(self):
        css = (ROOT / "web" / "input.css").read_text(encoding="utf-8")
        block = css.split('@media (prefers-reduced-motion: reduce)', 1)[1]
        for marker in ('.beam,.scan-plane,.glitch-band { display:none !important; }',
                       '#holo.glitch .conversation-head h1'):
            self.assertIn(marker, block)
        js = (ROOT / "web" / "hud.js").read_text(encoding="utf-8")
        self.assertIn('if (!reduceMotion && holo) {', js)

    def test_deboxed_conversation(self):
        css = (ROOT / "web" / "input.css").read_text(encoding="utf-8")
        for marker in ('border-radius:50%; width:46px; height:46px',
                       'border-bottom:1px solid var(--line)',
                       'left:56px; bottom:140px; width:220px; height:220px',
                       '.conversation::before'):
            self.assertIn(marker, css)
        js = (ROOT / "web" / "hud.js").read_text(encoding="utf-8")
        self.assertIn("orbName.textContent = state.display", js)

    def test_ambient_voice(self):
        self.assertIn('id="notice" class="notice" role="status"', _PAGE)
        js = (ROOT / "web" / "hud.js").read_text(encoding="utf-8")
        self.assertIn("function notice(text)", js)
        self.assertIn("w.className = 'sr-only'", js)
        self.assertNotIn("'SYS', 'sys'", js)
        css = (ROOT / "web" / "input.css").read_text(encoding="utf-8")
        self.assertIn('.notice.show { opacity:.75', css)
        self.assertIn('.line.ai { color:#eaf7ff; font-size:1.18em', css)


if __name__ == "__main__":
    unittest.main()
