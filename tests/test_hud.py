import json
import sys
import threading
import unittest
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from jarvis_ultron.app import Assistant
from jarvis_ultron.config import Settings
from jarvis_ultron.hud import make_server
from jarvis_ultron.memory import MemoryStore


class TestHud(unittest.TestCase):
    def test_state_and_mode_post(self):
        a = Assistant(settings=Settings(brain="mock", db_path=":memory:"), memory=MemoryStore(":memory:"))
        srv = make_server("127.0.0.1", 0, a)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/state", timeout=5) as r:
                state = json.loads(r.read())
            self.assertEqual(state["mode"], "jarvis")

            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/mode",
                data=json.dumps({"mode": "ultron"}).encode(),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5) as r:
                state = json.loads(r.read())
            self.assertEqual(state["mode"], "ultron")
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
