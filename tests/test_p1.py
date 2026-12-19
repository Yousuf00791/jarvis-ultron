import json
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from jarvis_ultron.app import Assistant
from jarvis_ultron.config import Settings
from jarvis_ultron.hud import _PAGE, make_server
from jarvis_ultron.memory import MemoryStore

ROOT = Path(__file__).resolve().parents[1]


class TestP1Hud(unittest.TestCase):
    def test_conversation_first_markup(self):
        for marker in ('class="conversation', 'id="mic"', 'id="partial"',
                       'aria-label="Assistant conversation"', 'id="log"'):
            self.assertIn(marker, _PAGE)

    def test_js_has_voice_loop(self):
        js = (ROOT / "web" / "hud.js").read_text(encoding="utf-8")
        for marker in ('/api/listen-once', '/api/partial', 'micBusy', 'MOTION', 'pollPartial'):
            self.assertIn(marker, js)

    def test_endpoints(self):
        a = Assistant(settings=Settings(brain="mock", db_path=":memory:"), memory=MemoryStore(":memory:"))
        srv = make_server("127.0.0.1", 0, a)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{port}"
        try:
            with urllib.request.urlopen(base + "/api/state", timeout=5) as r:
                self.assertIn("activity", json.loads(r.read()))
            with urllib.request.urlopen(base + "/api/partial", timeout=5) as r:
                d = json.loads(r.read())
                self.assertIn("text", d)
                self.assertIn("activity", d)
            try:
                urllib.request.urlopen(urllib.request.Request(base + "/api/listen-once", data=b"{}",
                    headers={"Content-Type": "application/json"}, method="POST"), timeout=5)
                self.fail("expected 503 when no voice loop")
            except urllib.error.HTTPError as e:
                self.assertEqual(e.code, 503)
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
