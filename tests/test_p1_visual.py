import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from jarvis_ultron.hud import _PAGE

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "web" / "hud.js").read_text(encoding="utf-8")
CSS = (ROOT / "web" / "input.css").read_text(encoding="utf-8")


class TestP1VisualRedesign(unittest.TestCase):
    def test_particle_core_and_saturated_persona_colors(self):
        for marker in ('CLOUD_COUNT = 5200', 'cloudGeo.setAttribute(\'aSeed\'',
                       'cloudUniforms', 'uCore', 'uEdge', 'uMorph',
                       'ringMat.color.copy(ring)', 'starGeo'):
            self.assertIn(marker, JS)
        self.assertIn('mix(uCore, uEdge, vRad * 0.85)', JS)
        self.assertNotIn('uFresnel', JS)
        self.assertNotIn('fresnelUniforms', JS)

    def test_hero_orb_and_mobile_presence(self):
        self.assertIn('left:50%; top:40%; transform:translate(-50%,-50%) translateZ(120px)', CSS)
        self.assertIn('left:6vw; right:6vw; top:auto; bottom:24px; height:32vh', CSS)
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
        self.assertIn('UnrealBloomPass(new THREE.Vector2(140, 140), 0.18', JS)
        self.assertEqual(JS.count('text-shadow:0 0 24px color-mix'), 0)

    def test_orb_hero_composition(self):
        self.assertNotIn('id="name"', _PAGE)
        self.assertNotIn('id="tagline"', _PAGE)
        self.assertIn('DIRECTIVE LOG // SESSION 01', _PAGE)
        self.assertIn('width:min(44vh,420px); height:min(44vh,420px)', CSS)
        self.assertIn('#orb{display:block;left:50%;top:24%', CSS)

    def test_repetition_removed(self):
        self.assertNotIn('id="modeChip"', _PAGE)
        self.assertNotIn('id="deckMode"', _PAGE)
        self.assertNotIn('modeChip.textContent', JS)
        self.assertNotIn('deckMode.textContent', JS)


if __name__ == "__main__":
    unittest.main()
