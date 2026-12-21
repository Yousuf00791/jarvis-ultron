import sys
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from jarvis_ultron.app import Assistant
from jarvis_ultron.hud import _PAGE

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "web" / "hud.js").read_text(encoding="utf-8")
CSS = (ROOT / "web" / "input.css").read_text(encoding="utf-8")
APP = (ROOT / "src" / "jarvis_ultron" / "app.py").read_text(encoding="utf-8")
HUD = (ROOT / "src" / "jarvis_ultron" / "hud.py").read_text(encoding="utf-8")
LISTEN = (ROOT / "src" / "jarvis_ultron" / "listen.py").read_text(encoding="utf-8")


class TestP0ReviewFixes(unittest.TestCase):
    def test_chat_reply_cannot_be_invalidated_by_polling(self):
        self.assertIn("let refreshSeq = 0;   // refresh() only", JS)
        self.assertEqual(JS.count("const seq = ++refreshSeq"), 1)  # refresh() alone
        self.assertNotIn("if (seq !== refreshSeq) return;", JS.split("async function sendChat()")[1].split("}")[0])
        self.assertIn("let chatBusy = false;", JS)
        self.assertIn("input.disabled = true;", JS)
        self.assertIn("if (!delivered && activity === 'thinking') setState('idle');", JS)
        self.assertIn("e.key === 'Enter' && !e.isComposing", JS)

    def test_mic_really_cancels(self):
        self.assertIn('if (micBusy) {', JS)
        self.assertIn('micController?.abort()', JS)
        self.assertIn("fetchJson('/api/listen-cancel'", JS)
        self.assertIn('"cancelled": assistant.cancel_listen()', HUD)
        self.assertIn('"cancelled": cancelled', APP)
        self.assertNotIn("aria-busy", JS)
        self.assertIn('aria-pressed="false"', _PAGE)
        self.assertIn("cancel.is_set()", LISTEN)
        a = object.__new__(Assistant)
        a._mic_lock = threading.Lock()
        a._cancel_mic = threading.Event()
        self.assertFalse(a.cancel_listen())
        self.assertTrue(a._cancel_mic.is_set())

    def test_server_activity_is_honoured(self):
        self.assertIn("s.activity !== 'idle' && s.activity !== activity", JS)
        self.assertIn("setState(s.activity)", JS)

    def test_combined_breakpoint(self):
        self.assertIn("@media (max-height:620px) and (min-width:701px)", CSS)
        self.assertIn("@media (max-width:700px) and (max-height:620px)", CSS)
        block = CSS.split("@media (max-width:700px) and (max-height:620px)", 1)[1]
        self.assertIn("flex-direction:row", block)
        self.assertIn("left:12px;right:12px", block)

    def test_live_regions_trimmed(self):
        self.assertNotIn('class="status-island hud-glass holo-glass" role="status"', _PAGE)
        self.assertNotIn('id="reminders" class="reminders" role="status"', _PAGE)
        self.assertNotIn('class="transcript" aria-live="polite"', _PAGE)
        self.assertNotIn('id="stateAnnounce"', _PAGE)
        self.assertIn('id="notice" class="notice" aria-hidden="true"', _PAGE)
        self.assertIn('id="announce" class="sr-only" role="status" aria-live="polite" aria-atomic="true"', _PAGE)
        self.assertEqual(_PAGE.count('aria-live='), 1)
        self.assertIn("n.classList.remove('show'); n.textContent = ''", JS)

    def test_contrast_and_motion_preference(self):
        self.assertNotIn("opacity:.72", CSS)
        self.assertNotIn("opacity:.45", CSS)
        self.assertIn(".notice.show { opacity:1", CSS)
        self.assertIn("color-scheme:dark", CSS)
        self.assertIn('theme-color" content="#03060b', _PAGE)
        self.assertIn("motionQuery.addEventListener('change'", JS)
        self.assertIn("let animating = false;", JS)

    def test_parallax_does_not_move_controls(self):
        self.assertIn("e.target.closest('main, aside, header, button, input')", JS)


if __name__ == "__main__":
    unittest.main()
