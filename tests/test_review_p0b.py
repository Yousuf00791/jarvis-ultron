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
        self.assertIn('let motionPaused = motionQuery.matches;', JS)
        self.assertIn('syncMotionButton();', JS)
        self.assertIn('body.motion-allowed .holo-stage', CSS)
        self.assertIn("document.body.classList.toggle('motion-paused', off)", JS)
        self.assertIn('body.motion-paused .holo-stage', CSS)
        self.assertIn('body.motion-paused .glitch-band', CSS)

    def test_audio_state_machine(self):
        for marker in ('let speakSeq = 0;', 'const seq = ++speakSeq;', 'URL.revokeObjectURL(objectUrl)',
                       'speechSynthesis.cancel();', 'if (seq !== speakSeq) return;',
                       'if (seq !== speakSeq) { URL.revokeObjectURL(url); return; }',
                       "el.setAttribute('aria-hidden', 'true')",
                       "if (activity === 'speaking') setState('idle');",
                       "(!audioActive || s.activity === 'speaking')"):
            self.assertIn(marker, JS)
        # The finish guard must not depend on a sequence captured before
        # speak()'s own setState('speaking') bumps it — that left SPEAKING stuck.
        self.assertNotIn('activitySeq', JS)

    def test_state_announcer_and_glitch_discipline(self):
        self.assertIn('id="announce" class="sr-only" role="status" aria-live="polite" aria-atomic="true"', _PAGE)
        self.assertNotIn('stateAnnounce', _PAGE + JS)
        self.assertIn("announce(state.display + ' is ' + next)", JS)
        self.assertIn("if (next === 'listening' || next === 'thinking')", JS)
        self.assertIn('let glitchArmed = false;', JS)
        self.assertIn('glitchArmed = true;', JS)
        self.assertNotIn("if (!reduceMotion && holo)", JS)

    def test_barge_in_and_focus_restraint(self):
        for marker in ('function stopSpeech()', 'function revealAiLine()',
                       'if (activity === \'speaking\' || audioActive) stopSpeech();',
                       'const hadFocus = document.activeElement === input;',
                       'if (hadFocus) input.focus();',
                       'let modeSeq = 0;', 'if (seq !== modeSeq) return;'):
            self.assertIn(marker, JS)
        self.assertGreaterEqual(JS.count('if (activity === \'speaking\' || audioActive) stopSpeech();'), 3)
        self.assertNotIn('send.disabled = false;\n    input.focus();', JS)
        self.assertIn('input.value = h.dataset.hint;', JS)

    def test_persona_glitch_palette(self):
        self.assertIn('--glitchAlt:', CSS)
        self.assertNotIn('rgba(255,40,100', CSS)
        self.assertNotIn('rgba(40,200,255', CSS)
