import sys
import tempfile
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from jarvis_ultron.app import Assistant
from jarvis_ultron.config import Settings
from jarvis_ultron.evals import run_evals
from jarvis_ultron.memory import MemoryStore
from jarvis_ultron.modes import Mode
from jarvis_ultron.router import route


def make(mode=Mode.JARVIS, allow=False, mem=None, **kw):
    mem = mem or MemoryStore(":memory:")
    settings = Settings(brain="mock", db_path=":memory:", allow_actions=allow)
    return Assistant(settings=settings, memory=mem, mode=mode, **kw), mem


class TestSemanticMemory(unittest.TestCase):
    def test_memory_search_action(self):
        a, mem = make()
        a.handle("remember that my city is Dubai")
        reply = a.handle("search your memory for Dubai")
        self.assertIn("Dubai", reply)


class TestReembed(unittest.TestCase):
    def test_reembed_migrates_to_new_model(self):
        mem = MemoryStore(":memory:")
        mem.remember("city", "Dubai")  # stored with default (hash) via Assistant below

        class FakeEmb:
            name = "fake-emb"

            def embed(self, text):
                return [1.0, 0.0] if "dubai" in text.lower() else [0.0, 1.0]

        a, _ = make(mem=mem, embedder=FakeEmb())
        # Assistant init re-embedded with FakeEmb; semantic search now works
        hits = mem.search_semantic("dubai", FakeEmb())
        self.assertEqual(hits[0][0], "city")


class TestFileTools(unittest.TestCase):
    def test_write_read_list_search_and_sandbox(self):
        with tempfile.TemporaryDirectory() as td:
            a, _ = make(mode=Mode.FRIDAY, allow=True, workspace=td)
            reply = a.handle("write hello from jarvis to file note.txt")
            self.assertIn("Wrote", reply)
            self.assertTrue((Path(td) / "note.txt").exists())
            reply = a.handle("read file note.txt")
            self.assertIn("hello from jarvis", reply)
            reply = a.handle("list files")
            self.assertIn("note.txt", reply)
            reply = a.handle("search files for hello")
            self.assertIn("note.txt:1", reply)
            reply = a.handle("read file ../secret.txt")
            self.assertIn("outside the workspace", reply)


class TestRunCommandGate(unittest.TestCase):
    def test_dangerous_needs_approval_even_for_friday(self):
        calls = []

        def runner(argv, cwd=None, timeout=None):
            calls.append(argv)
            return types.SimpleNamespace(stdout="ran-ok", stderr="", returncode=0)

        a, _ = make(mode=Mode.FRIDAY, allow=True, command_runner=runner)
        reply = a.handle("run command git status")
        self.assertIn("approval", reply.lower())
        self.assertEqual(calls, [])
        reply = a.handle("approve")
        self.assertEqual(calls, [["git", "status"]])
        self.assertIn("ran-ok", reply)


class TestJobs(unittest.TestCase):
    def test_due_job_runs_once(self):
        a, mem = make()
        mem.add_job("calc-check", 30, "what is 2 times 3")
        out = a.check_jobs(speak=False)
        self.assertIn("That is 6", out)
        self.assertEqual(mem.due_jobs(), [])


class TestCalendarIntent(unittest.TestCase):
    def test_add_meeting_route(self):
        mem = MemoryStore(":memory:")
        r = route("add meeting dentist tomorrow at 3pm", memory=mem, current_mode=Mode.JARVIS)
        # router expects HH:MM form
        self.assertIsNone(r.action_name)
        r = route("add meeting dentist tomorrow at 15:00", memory=mem, current_mode=Mode.JARVIS)
        self.assertEqual(r.action_name, "calendar_create")
        self.assertIn("T15:00", r.action_args["start_iso"])


class TestEvals(unittest.TestCase):
    def test_all_pass_with_mock(self):
        a, _ = make()
        summary = run_evals(a, verbose=False)
        self.assertEqual(summary["passed"], summary["total"])


if __name__ == "__main__":
    unittest.main()
