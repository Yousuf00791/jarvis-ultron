import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from jarvis_ultron.hud import _PAGE

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "web" / "hud.js").read_text(encoding="utf-8")
CSS = (ROOT / "web" / "input.css").read_text(encoding="utf-8")


class TestReviewCorrectnessFixes(unittest.TestCase):
    def test_motion_pause_control(self):
        self.assertIn('id="motion" class="motion-btn"', _PAGE)
        self.assertIn('let motionPaused = false;', JS)
        self.assertIn("document.body.classList.toggle('motion-paused', motionPaused)", JS)
        self.assertIn('body.motion-paused .holo-stage', CSS)
        self.assertIn('body.motion-paused .glitch-band', CSS)

    def test_audio_state_machine(self):
        for marker in ('let speakSeq = 0;', 'const seq = ++speakSeq;', 'URL.revokeObjectURL(objectUrl)',
                       'speechSynthesis.cancel();', 'if (seq !== speakSeq) return;',
                       "log.setAttribute('aria-live', 'off')",
                       "(!audioActive || s.activity === 'speaking')"):
            self.assertIn(marker, JS)

    def test_state_announcer_and_glitch_discipline(self):
        self.assertIn('id="stateAnnounce" class="sr-only" role="status"', _PAGE)
        self.assertIn("announcer.textContent = state.display + ' is ' + next", JS)
        self.assertIn('let glitchArmed = false;', JS)
        self.assertIn('glitchArmed = true;', JS)
        self.assertNotIn("if (!reduceMotion && holo)", JS)

    def test_persona_glitch_palette(self):
        self.assertIn('--glitchAlt:', CSS)
        self.assertNotIn('rgba(255,40,100', CSS)
        self.assertNotIn('rgba(40,200,255', CSS)
