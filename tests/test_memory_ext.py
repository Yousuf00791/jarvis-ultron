import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from jarvis_ultron.memory import MemoryStore


class TestMemoryExt(unittest.TestCase):
    def setUp(self):
        self.mem = MemoryStore(":memory:")

    def test_fts_search(self):
        self.mem.remember("city", "Dubai")
        self.mem.remember("name", "Yousuf")
        hits = self.mem.search_facts("Dubai")
        self.assertIn(("city", "Dubai"), hits)

    def test_triples(self):
        self.mem.add_triple("yousuf", "lives_in", "Dubai")
        self.mem.add_triple("yousuf", "likes", "robots")
        triples = dict(self.mem.triples_for("yousuf"))
        self.assertEqual(triples["lives_in"], "Dubai")

    def test_reminders_due_and_complete(self):
        past = datetime.now(timezone.utc) - timedelta(minutes=1)
        rid = self.mem.add_reminder("call mom", past)
        due = self.mem.due_reminders()
        self.assertEqual([r["text"] for r in due], ["call mom"])
        self.mem.complete_reminder(rid)
        self.assertEqual(self.mem.due_reminders(), [])


if __name__ == "__main__":
    unittest.main()
