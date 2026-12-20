import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from jarvis_ultron.hud import _PAGE

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "web" / "hud.js").read_text(encoding="utf-8")
CSS = (ROOT / "web" / "input.css").read_text(encoding="utf-8")
HUD = (ROOT / "src" / "jarvis_ultron" / "hud.py").read_text(encoding="utf-8")


class TestVoiceOutput(unittest.TestCase):
    def test_backend_serves_piper_wav(self):
        self.assertIn('self.path == "/api/tts"', HUD)
        self.assertIn('getattr(assistant.tts, "synthesize_wav", None)', HUD)
        self.assertIn('"Content-Type", "audio/wav"', HUD)
        self.assertIn("synth(text, assistant.persona)", HUD)

    def test_frontend_plays_and_analyses_real_audio(self):
        for marker in ('async function speak(text)', 'createMediaElementSource(audio)',
                       'getByteFrequencyData(freqData)', 'let audioActive = false',
                       'let speakEnabled = true', 'audio.onended', 'speechSynthesis.speak(u)',
                       "next === 'speaking' && !audioActive"):
            self.assertIn(marker, JS)
        # Every reply path speaks, not just one.
        self.assertIn("speak(r.reply);", JS)
        self.assertIn("speak(result.greeting);", JS)

    def test_speaker_toggle(self):
        self.assertIn('id="sound" class="sound-btn" aria-pressed="true"', _PAGE)
        self.assertIn('const soundBtn = document.getElementById(\'sound\')', JS)
        self.assertIn('.sound-btn[aria-pressed="true"]', CSS)

    def test_waveform_is_not_a_fake_loop(self):
        self.assertNotIn('@keyframes waveBar', CSS)
        self.assertIn('transform:scaleY(.6)', CSS)
        self.assertIn('waveBars.forEach', JS)


if __name__ == "__main__":
    unittest.main()
