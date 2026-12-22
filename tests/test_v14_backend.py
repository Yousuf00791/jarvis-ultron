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
from jarvis_ultron.router import route


class TestV14ReminderComplete(unittest.TestCase):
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

    def pending(self):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/reminders", timeout=5) as r:
            return json.loads(r.read())["pending"]

    def test_complete_validates_and_removes_pending(self):
        due = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1)
        rid = self.assistant.memory.add_reminder("call mom", due)
        self.assertEqual([r["id"] for r in self.pending()], [rid])

        status, body = self.post("/api/reminders/complete", {"id": rid})
        self.assertEqual(status, 200)
        self.assertEqual(body, {"completed": True, "id": rid})
        self.assertEqual(self.pending(), [])

        # Already-completed, unknown and malformed ids never touch the store.
        self.assertEqual(self.post("/api/reminders/complete", {"id": rid})[0], 404)
        self.assertEqual(self.post("/api/reminders/complete", {"id": rid + 999})[0], 404)
        self.assertEqual(self.post("/api/reminders/complete", {"id": "abc"})[0], 400)
        self.assertEqual(self.post("/api/reminders/complete", {})[0], 400)

    def test_palette_remind_rewrite_reaches_router(self):
        mem = MemoryStore(":memory:")
        r = route("remind me to call mom in 5 minutes", memory=mem, current_mode=Mode.JARVIS)
        self.assertTrue(r.handled)
        self.assertEqual(r.intent, "reminder")
        pending = mem.pending_reminders()
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["text"], "call mom")


if __name__ == "__main__":
    unittest.main()
