import json
import sys
import threading
import unittest
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from jarvis_ultron.actions import telemetry
from jarvis_ultron.app import Assistant
from jarvis_ultron.config import Settings
from jarvis_ultron.hud import make_server
from jarvis_ultron.memory import MemoryStore


class TestTelemetry(unittest.TestCase):
    def test_telemetry_shape(self):
        data = telemetry()
        for key in ("cpu_cores", "disk_used_gb", "disk_total_gb", "memory_percent",
                    "memory_available_gb", "time"):
            self.assertIn(key, data)

    def test_endpoint_returns_json(self):
        a = Assistant(settings=Settings(brain="mock", db_path=":memory:"), memory=MemoryStore(":memory:"))
        srv = make_server("127.0.0.1", 0, a)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/telemetry", timeout=5) as r:
                self.assertEqual(r.status, 200)
                data = json.loads(r.read())
            self.assertIn("cpu_cores", data)
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
