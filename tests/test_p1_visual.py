import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from jarvis_ultron.hud import _PAGE

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "web" / "hud.js").read_text(encoding="utf-8")
CSS = (ROOT / "web" / "input.css").read_text(encoding="utf-8")


class TestP1VisualRedesign(unittest.TestCase):
    def test_persona_silhouettes_and_saturated_rim(self):
        for marker in ('OctahedronGeometry(1.12, 1)', 'DodecahedronGeometry(1.08, 0)',
                       'IcosahedronGeometry(1.1, 1)', 'function setWireGeometry(mode)',
                       'if (wireMode !== state.mode) setWireGeometry(state.mode)',
                       'irisMat', 'coreMat.color.copy(deep)'):
            self.assertIn(marker, JS)
        self.assertIn('vec3 col=uColor*(0.32+1.2*f);', JS)
        self.assertNotIn('vec3(0.2)*f*uBrightness', JS)
        self.assertIn('wireframe: true, transparent: true, opacity: 0.78', JS)
        self.assertIn('SphereGeometry(0.62, 48, 48)', JS)

    def test_hero_orb_and_mobile_presence(self):
        self.assertIn('left:36px; bottom:110px; width:320px; height:320px', CSS)
        self.assertIn('left:388px; right:40px; top:104px; bottom:24px', CSS)
        self.assertIn('class="mobile-core"', _PAGE)
        self.assertIn('id="mobileInitial"', _PAGE)
        self.assertIn('.mobile-core{display:grid', CSS)
        self.assertIn('mobileInitial.textContent = state.display[0]', JS)

    def test_designed_idle_state(self):
        for marker in ('class="standby-lead"', 'class="standby-options"', 'class="hint"',
                       'data-hint="what can you do"', 'class="standby-foot"'):
            self.assertIn(marker, _PAGE)
        self.assertIn('document.querySelectorAll(\'.hint\').forEach', JS)
        self.assertNotIn('aria-hidden="true">AWAITING DIRECTIVE', _PAGE)

    def test_glow_discipline_and_display_type(self):
        self.assertIn('--font-display:', CSS)
        self.assertIn('font-family:var(--font-display)', CSS)
        self.assertIn('color-mix(in srgb,var(--c) 4%,transparent)', CSS)
        self.assertNotIn('class="beam beam-a"', _PAGE)
        self.assertNotIn('bgUniforms.u_colors = [getShaderColorFromString(hex)', JS)
        self.assertIn('UnrealBloomPass(new THREE.Vector2(140, 140), 0.28', JS)
        self.assertEqual(JS.count('text-shadow:0 0 24px color-mix'), 0)

    def test_repetition_removed(self):
        self.assertNotIn('id="modeChip"', _PAGE)
        self.assertNotIn('id="deckMode"', _PAGE)
        self.assertNotIn('modeChip.textContent', JS)
        self.assertNotIn('deckMode.textContent', JS)


if __name__ == "__main__":
    unittest.main()
