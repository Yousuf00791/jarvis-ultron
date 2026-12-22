import datetime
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
from jarvis_ultron.hud import make_server
from jarvis_ultron.memory import MemoryStore
from jarvis_ultron.modes import Mode


class TestV15MacrosAndSessions(unittest.TestCase):
    def setUp(self):
        self.assistant = Assistant(settings=Settings(brain="mock", db_path=":memory:"),
                                   memory=MemoryStore(":memory:"))
        self.srv = make_server("127.0.0.1", 0, self.assistant)
        self.port = self.srv.server_address[1]
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def post(self, path, payload):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def delete(self, path):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            headers={"Content-Type": "application/json"}, method="DELETE")
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_macros_crud(self):
        # GET empty
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/macros", timeout=5) as r:
            self.assertEqual(json.loads(r.read())["macros"], [])

        # Add macro
        status, body = self.post("/api/macros", {"action": "add", "name": "greet", "text": "hello world"})
        self.assertEqual(status, 200)
        self.assertEqual(body, {"saved": True, "name": "greet"})

        # GET now shows macro
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/macros", timeout=5) as r:
            macros = json.loads(r.read())["macros"]
        self.assertEqual(len(macros), 1)
        self.assertEqual(macros[0]["name"], "greet")
        self.assertEqual(macros[0]["text"], "hello world")

        # Delete macro
        status, body = self.post("/api/macros", {"action": "delete", "name": "greet"})
        self.assertEqual(status, 200)
        self.assertEqual(body, {"deleted": True})

        # DELETE non-existent
        status, body = self.post("/api/macros", {"action": "delete", "name": "nope"})
        self.assertEqual(status, 200)
        self.assertEqual(body, {"deleted": False})

    def test_session_save_load(self):
        snapshot = {"facts": [["city", "Dubai"]], "recent": ["/status", "/scan"]}

        # Save session
        status, body = self.post("/api/session/save", {"name": "morning", "snapshot": snapshot})
        self.assertEqual(status, 200)
        self.assertEqual(body, {"saved": True, "name": "morning"})

        # Load session
        status, body = self.post("/api/session/load", {"name": "morning"})
        self.assertEqual(status, 200)
        self.assertEqual(body["snapshot"], snapshot)
        self.assertEqual(body["name"], "morning")

        # Load non-existent
        status, body = self.post("/api/session/load", {"name": "ghost"})
        self.assertEqual(status, 404)

    def test_reminder_cancel_endpoint(self):
        mem = self.assistant.memory
        due = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1)
        rid = mem.add_reminder("test cancel", due)

        # Confirm it's pending
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/reminders", timeout=5) as r:
            pending = json.loads(r.read())["pending"]
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["id"], rid)

        # Cancel via DELETE
        status, body = self.delete(f"/api/reminders/{rid}")
        self.assertEqual(status, 200)
        self.assertEqual(body, {"deleted": True, "id": rid})

        # Confirm it's gone
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/reminders", timeout=5) as r:
            pending = json.loads(r.read())["pending"]
        self.assertEqual(len(pending), 0)

        # DELETE non-existent
        status, body = self.delete(f"/api/reminders/{rid + 999}")
        self.assertEqual(status, 404)

    def test_macro_validation(self):
        # Missing name
        status, body = self.post("/api/macros", {"action": "add", "name": "", "text": "hi"})
        self.assertEqual(status, 400)

        # Missing text
        status, body = self.post("/api/macros", {"action": "add", "name": "x", "text": ""})
        self.assertEqual(status, 400)

        # Unknown action
        status, body = self.post("/api/macros", {"action": "bogus", "name": "x", "text": "hi"})
        self.assertEqual(status, 400)


if __name__ == "__main__":
    unittest.main()
