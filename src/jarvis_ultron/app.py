from __future__ import annotations

import glob
import os
import shutil
import subprocess
import threading
import time
from urllib.parse import urlparse

from .actions import ToolContext, ToolRegistry, build_registry, gate_allows
from .embeddings import get_embedder
from .brain import Brain, get_brain
from .config import Settings
from .memory import MemoryStore
from .modes import Mode, PERSONAS, parse_mode, strip_wake_word
from .router import route
from .services import ServiceRegistry, ServiceSpec
from .dashboard import get_dashboard
from .agents import get_orchestrator, AgentResult, get_workflow_engine, WorkflowStep
from .voice import PrintTTS

_APPROVE = {"approve", "yes", "do it", "confirm", "go ahead", "yes do it"}
_CANCEL = {"cancel", "never mind", "nevermind", "no"}


def speak_enabled() -> bool:
    """Helper: check if voice output is enabled (mirrors HUD state)."""
    return True  # The HUD tracks this; server-side defaults to on


class Assistant:
    """Orchestrator: wake/mode -> reminders -> router/tools -> brain -> TTS."""

    def __init__(
        self,
        settings: Settings | None = None,
        brain: Brain | None = None,
        tts=None,
        memory: MemoryStore | None = None,
        mode: Mode = Mode.JARVIS,
        registry: ToolRegistry | None = None,
        google=None,
        adb=None,
        mcp_clients=(),
        opener=None,
        embedder=None,
        workspace=None,
        command_runner=None,
    ):
        self.settings = settings or Settings.from_env()
        self.brain = brain or get_brain(self.settings)
        self.tts = tts or PrintTTS()
        self.memory = memory or MemoryStore(self.settings.db_path)
        self.mode = mode
        self._pending: tuple[str, dict] | None = None
        self._lock = threading.RLock()  # HUD threads + listen loop share one assistant
        self.activity = "idle"  # idle | listening | thinking | speaking (for HUD)
        self._last_partial = ""
        self._session_start = time.time()
        self.voice_loop = None  # set by CLI when --listen is active
        self._mic_lock = threading.Lock()  # serializes mic turns, not the whole assistant
        self._cancel_mic = threading.Event()  # set by HUD to stop an in-progress mic turn
        self.embedder = embedder or get_embedder(self.settings.embed, self.settings.ollama_base, self.settings.embed_model)
        try:
            self.memory.set_embedder(self.embedder)
            if getattr(self.embedder, "name", "hash-256") != "hash-256":
                self.memory.reembed_all(self.embedder)  # migrate vectors from any previous embedder
        except Exception:
            pass
        if registry is not None:
            self.registry = registry
        else:
            ctx = ToolContext(settings=self.settings, memory=self.memory, google=google, adb=adb,
                              brain=self.brain, opener=opener, embedder=self.embedder,
                              workspace=workspace or self.settings.workspace,
                              command_runner=command_runner)
            self.registry = build_registry(ctx, mcp_clients=mcp_clients)

        # ---- Service Registry (V18) ----
        self.service_registry = ServiceRegistry()
        self._register_default_services()
        self.service_registry.start_poller()

        # ---- Agent Orchestrator (V18 Phase 3) ----
        self.orchestrator = get_orchestrator()
        self._last_agent: str | None = None
        self._last_agent_confidence: float = 0.0
        self._agent_confidences: dict[str, float] = {}

        # ---- Workflow Engine (V19 Phase 2) ----
        self.workflow_engine = get_workflow_engine()
        self._register_default_workflows()

    @property
    def persona(self):
        return PERSONAS[self.mode]

    def on_partial(self, text: str) -> None:
        with self._lock:
            self._last_partial = text

    def set_activity(self, value: str) -> None:
        with self._lock:
            self.activity = value

    def cancel_listen(self) -> bool:
        """Ask the active mic turn to stop at the next frame boundary."""
        active = self._mic_lock.locked()
        self._cancel_mic.set()
        return active

    def listen_once(self) -> dict:
        """One backend mic turn. Never holds the state lock across blocking I/O."""
        if self.voice_loop is None:
            raise RuntimeError("Voice loop is not active. Start the assistant with --listen.")
        if not self._mic_lock.acquire(blocking=False):
            raise RuntimeError("A voice turn is already in progress. Wait for it to finish.")
        try:
            self._cancel_mic.clear()
            with self._lock:
                self.activity = "listening"
                self._last_partial = ""
            try:
                transcript = self.voice_loop.run_once(bypass_wake=True)
                reply = getattr(self.voice_loop, "last_reply", "")
            finally:
                with self._lock:
                    self.activity = "idle"
            cancelled = self._cancel_mic.is_set()
            return {"transcript": transcript or "", "reply": reply or "", "cancelled": cancelled}
        finally:
            self._mic_lock.release()

    def switch_mode(self, mode: Mode) -> str:
        with self._lock:
            self.mode = mode
            self.activity = "idle"
            p = PERSONAS[mode]
        return f"{p.display} online. {p.greeting}"

    def execute_tool(self, name: str, args: dict, approved: bool = False) -> str:
        spec = self.registry.tools.get(name)
        if spec is None:
            return f"Unknown tool: {name}"
        if not gate_allows(spec.risk, self.persona, bool(self.settings.allow_actions), approved):
            with self._lock:
                self._pending = (name, dict(args))
            return (f"That needs approval before I run '{name}'. "
                    "Say 'approve' to proceed, or start me with --allow-actions.")
        result = self.registry.call(name, args)
        return result.output

    def _due_prefix(self) -> str:
        try:
            due = self.memory.due_reminders()
        except Exception:
            return ""
        if not due:
            return ""
        lines = []
        for r in due:
            lines.append(f"Reminder: {r['text']}")
            self.memory.complete_reminder(int(r["id"]))
        return " ".join(lines) + " "

    def maybe_compact(self, threshold: int = 20, keep_recent: int = 10) -> bool:
        """Summarize older conversation into a stored fact when history grows."""
        try:
            history = self.memory.history(limit=200)
        except Exception:
            return False
        if len(history) <= threshold:
            return False
        older = history[:-keep_recent] if keep_recent else history
        transcript = "\n".join(f"{m['role']}: {m['content']}" for m in older)
        prev = self.memory.recall("summary") or ""
        system = self.persona.system_prompt + " Summarize the conversation into durable facts. Be brief."
        user = (f"Previous summary: {prev}\n\nNewer messages to merge:\n{transcript}" if prev
                else f"Summarize this conversation into durable facts:\n{transcript}")
        try:
            summary = self.brain.complete(system, user, self.mode)
        except Exception:
            return False
        if summary:
            self.memory.remember("summary", summary.strip()[:2000])
            return True
        return False

    def check_jobs(self, speak: bool = True) -> str:
        """Run due scheduled jobs (query through the assistant), speak results."""
        try:
            due = self.memory.due_jobs()
        except Exception:
            return ""
        outs = []
        for job in due:
            reply = self.handle(job["query"], speak=False)
            self.memory.mark_job_run(int(job["id"]))
            outs.append(f"[{job['name']}] {reply}")
            if speak:
                self.tts.speak(reply, self.persona)
        return "\n".join(outs)

    def handle(self, text: str, speak: bool = True) -> str:
        with self._lock:
            self.activity = "thinking"
            try:
                return self._handle(text, speak=speak)
            finally:
                self.activity = "idle"

    def _handle(self, text: str, speak: bool = True) -> str:
        original = text.strip()
        if not original:
            return self.persona.greeting

        # Pending approval resolution ("approve" / "cancel")
        low0 = original.lower().strip(".!")
        if self._pending is not None and low0 in _APPROVE | _CANCEL:
            name, args = self._pending
            self._pending = None
            if low0 in _CANCEL:
                reply = f"Cancelled. I won't run '{name}'."
            else:
                reply = self.execute_tool(name, args, approved=True)
            self.memory.log("assistant", reply, self.mode.value)
            if speak:
                self.tts.speak(reply, self.persona)
            return reply

        # /mode ultron command (CLI + HUD)
        if original.lower().startswith("/mode"):
            target = parse_mode(original)
            reply = self.switch_mode(target) if target else "Usage: /mode jarvis|friday|ultron"
            self.memory.log("assistant", reply, self.mode.value)
            if speak:
                self.tts.speak(reply, self.persona)
            return reply

        # Wake word: "Ultron, ..." switches persona mid-conversation
        cleaned, wake_mode = strip_wake_word(original)
        if wake_mode is not None:
            self.mode = wake_mode
        user_text = cleaned or original

        self.memory.log("user", user_text, self.mode.value)

        result = route(user_text, self.memory, self.mode)
        if result.action_name == "plan_task":
            from .planner import Planner

            reply = Planner().execute((result.action_args or {}).get("task", user_text), self)
        elif result.action_name:
            reply = self.execute_tool(result.action_name, result.action_args or {})
        elif result.handled:
            if result.switch_mode is not None:
                self.mode = result.switch_mode
            reply = result.text
        else:
            system = self.persona.system_prompt
            try:
                facts = self.memory.relevant_context(user_text, self.embedder)
            except Exception:
                facts = ""
            if not facts:
                facts = self.memory.facts_context()
            ctx = {
                "assistant": self,
                "memory": self.memory,
                "facts": facts,
                "mode": self.mode.value,
                "orchestrator": self.orchestrator,
            }
            result: AgentResult = self.orchestrator.orchestrate(user_text, ctx)
            self._last_agent = result.agent
            self._last_agent_confidence = result.confidence
            self._agent_confidences[result.agent] = result.confidence
            reply = result.text

        reply = self._due_prefix() + reply
        self.memory.log("assistant", reply, self.mode.value)
        if speak:
            self.tts.speak(reply, self.persona)
        return reply

    # ---- Option A: AI/Brain Integration Depth ----

    def list_models(self) -> list[str]:
        """List available Ollama models via /api/tags."""
        import json, urllib.request, urllib.error
        base = self.settings.ollama_base.rstrip("/")
        try:
            req = urllib.request.Request(f"{base}/api/tags", headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = json.loads(resp.read())
            return [m.get("name", "") for m in (data.get("models") or []) if m.get("name")]
        except Exception:
            return []

    def switch_model(self, model_name: str) -> dict:
        """Switch the Ollama brain model at runtime."""
        if not model_name:
            return {"error": "model required"}, 400
        try:
            from .brain import OllamaBrain
            with self._lock:
                self.brain = OllamaBrain(self.settings.ollama_base, model_name, fallback=self.brain)
                self.settings.ollama_model = model_name
            return {"switched": True, "model": model_name}, 200
        except Exception as e:
            return {"error": str(e)}, 500

    def set_embed_provider(self, kind: str, model: str | None = None) -> dict:
        """Switch the embedding provider at runtime (hash | ollama)."""
        kind = (kind or "").lower()
        if kind not in ("hash", "ollama"):
            return {"error": "provider must be 'hash' or 'ollama'"}, 400
        try:
            from .embeddings import get_embedder
            model = model or self.settings.embed_model
            new_embedder = get_embedder(kind, self.settings.ollama_base, model)
            with self._lock:
                self.embedder = new_embedder
                self.memory.set_embedder(new_embedder)
                self.settings.embed = kind
                self.settings.embed_model = model
            return {"switched": True, "provider": kind, "model": model}, 200
        except Exception as e:
            return {"error": str(e)}, 500

    def get_pending(self) -> dict | None:
        """Return the pending tool call awaiting approval, or None."""
        with self._lock:
            pending = self._pending
        if pending is None:
            return None
        name, args = pending
        return {"name": name, "args": args}

    def approve_pending(self) -> str:
        """Approve the pending tool call and execute it."""
        with self._lock:
            pending = self._pending
            self._pending = None
        if pending is None:
            return "Nothing pending."
        name, args = pending
        reply = self.execute_tool(name, args, approved=True)
        self.memory.log("assistant", reply, self.mode.value)
        if speak_enabled():
            self.tts.speak(reply, self.persona)
        return reply

    def deny_pending(self) -> str:
        """Deny/cancel the pending tool call."""
        with self._lock:
            pending = self._pending
            self._pending = None
        if pending is None:
            return "Nothing pending."
        name, _ = pending
        reply = f"Cancelled. I won't run '{name}'."
        self.memory.log("assistant", reply, self.mode.value)
        return reply

    # ---- Option D: Observability / Audit Log ----

    def export_audit(self) -> list[dict]:
        """Export the full directive log as an audit trail."""
        try:
            with self._lock:
                return self.memory.history(limit=1000)
        except Exception:
            return []

    def add_audit_entry(self, actor: str, action: str, target: str, detail: str = "") -> dict:
        """Add an audit log entry."""
        try:
            self.memory.add_audit_entry(actor, action, target, detail)
            return {"added": True}
        except Exception as e:
            return {"error": str(e)}, 500

    def get_audit_log(self) -> list[dict]:
        """Get the audit log."""
        try:
            return self.memory.get_audit_log()
        except Exception:
            return []

    # ---- Option D (V18): Service Registry ----

    def _register_default_services(self) -> None:
        """Register built-in services that the HUD can monitor and control."""
        services = [
            ServiceSpec(
                name="jarvis-brain",
                command="python -m jarvis_ultron.cli --brain mock --hud 8765 --db data/live.db",
                interval=30,
                risk="safe",
                description="JARVIS brain process (HUD server)",
                enabled=True,
                auto_restart=False,
            ),
            ServiceSpec(
                name="reminder-checker",
                command="python -c \"from jarvis_ultron.memory import MemoryStore; m=MemoryStore('data/live.db'); print(len(m.pending_reminders()), 'pending')\"",
                interval=60,
                risk="safe",
                description="Checks for due reminders every minute",
                enabled=True,
                auto_restart=False,
            ),
            self._omniroute_service_spec(),
        ]
        for spec in services:
            self.service_registry.register(spec)

    @staticmethod
    def _node_version_ok(exe: str) -> bool:
        """True when ``exe`` is a Node runtime accepted by OmniRoute."""
        try:
            out = subprocess.run([exe, "-v"], capture_output=True, text=True, timeout=5).stdout.strip()
        except Exception:
            return False
        parts = out.lstrip("v").split(".")
        try:
            major, minor, patch = int(parts[0]), int(parts[1]), int(parts[2])
        except (ValueError, IndexError):
            return False
        return (major == 22 and (minor, patch) >= (22, 2)) or major >= 24

    def _find_omniroute_node(self, home: str) -> str:
        """Prefer a portable Node 24 bundled under ~/.omniroute/runtime, then PATH."""
        patterns = [
            os.path.join(home, "runtime", "node24", "*", "node.exe"),
            os.path.join(home, "runtime", "node24", "*", "bin", "node"),
        ]
        for pat in patterns:
            for cand in sorted(glob.glob(pat), reverse=True):
                if self._node_version_ok(cand):
                    return cand
        for name in ("node", "node.exe"):
            found = shutil.which(name)
            if found and self._node_version_ok(found):
                return found
        return ""

    def _omniroute_service_spec(self) -> ServiceSpec:
        """HUD service card for the local OmniRoute router shared with OpenCode."""
        base = (getattr(self.settings, "omniroute_base", "") or "http://127.0.0.1:20128/v1").rstrip("/")
        if not base.endswith("/v1"):
            base += "/v1"
        health_url = os.environ.get("OMNIROUTE_HEALTH_URL", "").strip() or f"{base}/models"
        command = os.environ.get("OMNIROUTE_START_COMMAND", "").strip()
        if not command:
            home = os.environ.get("OMNIROUTE_HOME", "").strip() or os.path.join(
                os.path.expanduser("~"), ".omniroute"
            )
            if os.path.exists(os.path.join(home, "scripts", "dev", "run-next.mjs")):
                node = self._find_omniroute_node(home)
                if node:
                    port = urlparse(base).port or 20128
                    if os.name == "nt":
                        command = (
                            f'cd /d "{home}" && set PORT={port}&& set HOST=127.0.0.1&& '
                            f'"{node}" scripts\\dev\\run-next.mjs dev'
                        )
                    else:
                        command = (
                            f'cd "{home}" && PORT={port} HOST=127.0.0.1 '
                            f'"{node}" scripts/dev/run-next.mjs dev'
                        )
        return ServiceSpec(
            name="omniroute",
            command=command,
            interval=15,
            risk="safe",
            description="OmniRoute local AI router (OpenAI-compatible gateway shared with OpenCode)",
            enabled=True,
            auto_restart=False,
            health_url=health_url,
        )

    def list_services(self) -> list[dict]:
        """List all registered services with their current health status."""
        # Poll only services whose last check is stale; the background poller
        # (10 s interval plus a slow probe) keeps the rest fresh, so frequent
        # HUD dashboard/service polls do not each block on slow external health
        # endpoints.
        self.service_registry.poll_all(max_age=15.0)
        return self.service_registry.list_services()

    def service_action(self, name: str, action: str) -> dict:
        """Perform an action on a service: start, stop, restart, poll, delete,
        toggle-enable, or toggle-auto-restart."""
        if action == "start":
            return self.service_registry.start(name)
        elif action == "stop":
            return self.service_registry.stop(name)
        elif action == "restart":
            return self.service_registry.restart(name)
        elif action == "poll":
            return self.service_registry.poll_service(name)
        elif action == "delete":
            ok = self.service_registry.unregister(name)
            if ok:
                return {"deleted": True, "name": name}
            return {"error": f"service not found: {name}"}, 404
        elif action == "toggle_enable":
            spec = self.service_registry.get(name)
            if spec is None:
                return {"error": f"service not found: {name}"}, 404
            spec.enabled = not spec.enabled
            return {"enabled": spec.enabled, "name": name}
        elif action == "toggle_auto_restart":
            spec = self.service_registry.get(name)
            if spec is None:
                return {"error": f"service not found: {name}"}, 404
            spec.auto_restart = not spec.auto_restart
            return {"auto_restart": spec.auto_restart, "name": name}
        else:
            return {"error": f"unknown action: {action}"}, 400

    def get_service_detail(self, name: str) -> dict | None:
        """Return detailed info for a single service including runtime metrics."""
        spec = self.service_registry.get(name)
        if spec is None:
            return None
        # Compute uptime from session start if process is running
        uptime = None
        if spec.pid is not None and spec.status == "online":
            uptime = time.time() - getattr(self, "_session_start", time.time())
        return {
            **spec.to_dict(),
            "uptime_seconds": uptime,
        }

    # ---- Agent Orchestrator (V18 Phase 3) ----

    def get_agent_roster(self) -> list[dict]:
        """Return the current agent roster with status and confidence."""
        orch = self.orchestrator
        now = time.time()
        roster = []
        for name, agent in orch.agents.items():
            roster.append({
                "name": name,
                "description": agent.description,
                "last_handled": name == self._last_agent,
                "confidence": self._agent_confidences.get(name, 0.0),
                "timestamp": now,
            })
        # Router is always shown first
        roster.insert(0, {
            "name": "router",
            "description": "Routes queries to specialist agents",
            "last_handled": self._last_agent is not None,
            "confidence": self._agent_confidences.get("router", 0.0),
            "timestamp": now,
        })
        return roster

    def get_agent_detail(self, name: str) -> dict | None:
        """Return detailed info for a single agent including history and pending tools."""
        return self.orchestrator.get_agent_detail(name)

    def get_pending_tools(self, agent_name: str | None = None) -> list[dict]:
        """Return pending tool approvals, optionally filtered by agent."""
        return self.orchestrator.get_pending_tools(agent_name)

    def approve_pending_tool(self, pending_id: str) -> dict:
        """Approve a pending tool by id."""
        ok = self.orchestrator.approve_tool(pending_id)
        if ok:
            return {"approved": True, "id": pending_id}
        return {"error": "pending tool not found"}, 404

    def deny_pending_tool(self, pending_id: str) -> dict:
        """Deny a pending tool by id."""
        ok = self.orchestrator.deny_tool(pending_id)
        if ok:
            return {"denied": True, "id": pending_id}
        return {"error": "pending tool not found"}, 404

    # ---- Workflow Engine (V19 Phase 2) ----

    def _register_default_workflows(self) -> None:
        """Register built-in workflow chains."""
        wf = self.workflow_engine

        # Research → Code → Automation pipeline
        wf.add_workflow(
            name="research_code_automate",
            description="Research a topic, write code, then schedule it",
            steps=[
                WorkflowStep(
                    agent="research",
                    input_template="Research this topic thoroughly: {input}",
                    output_key="research_output",
                ),
                WorkflowStep(
                    agent="code",
                    input_template="Based on this research: {prev_output}\n\nWrite code to implement: {input}",
                    output_key="code_output",
                ),
                WorkflowStep(
                    agent="automation",
                    input_template="Based on this code: {prev_output}\n\nCreate a scheduled job or reminder to: {input}",
                    output_key="automation_output",
                ),
            ],
        )

        # Research → Code pipeline
        wf.add_workflow(
            name="research_code",
            description="Research a topic, then write code based on findings",
            steps=[
                WorkflowStep(
                    agent="research",
                    input_template="Research this topic: {input}",
                    output_key="research_output",
                ),
                WorkflowStep(
                    agent="code",
                    input_template="Using this research: {prev_output}\n\nImplement: {input}",
                    output_key="code_output",
                ),
            ],
        )

        # Code → Automation pipeline
        wf.add_workflow(
            name="code_automate",
            description="Write code, then schedule it to run automatically",
            steps=[
                WorkflowStep(
                    agent="code",
                    input_template="Write code to: {input}",
                    output_key="code_output",
                ),
                WorkflowStep(
                    agent="automation",
                    input_template="Schedule this code to run: {prev_output}\n\nTask: {input}",
                    output_key="automation_output",
                ),
            ],
        )

    def get_workflows(self) -> list[dict]:
        """List all registered workflows."""
        wfs = self.workflow_engine.get_workflows()
        return [
            {
                "name": wf.name,
                "description": wf.description,
                "step_count": len(wf.steps),
                "steps": [{"agent": s.agent, "input_template": s.input_template} for s in wf.steps],
                "run_count": wf.run_count,
                "created_at": wf.created_at,
            }
            for wf in wfs
        ]

    def execute_workflow(self, name: str, input_text: str) -> dict:
        """Execute a workflow chain with the given input."""
        ctx = {
            "assistant": self,
            "memory": self.memory,
            "facts": "",
            "mode": self.mode.value,
        }
        try:
            run = self.workflow_engine.execute(name, input_text, ctx)
            return {
                "id": run.id,
                "workflow_name": run.workflow_name,
                "input_text": run.input_text,
                "status": run.status,
                "results": run.results,
                "final_output": run.final_output,
                "started_at": run.started_at,
                "completed_at": run.completed_at,
                "error": run.error,
            }
        except ValueError as e:
            return {"error": str(e)}, 404

    def get_workflow_run(self, run_id: str) -> dict | None:
        """Get a specific workflow run by id."""
        run = self.workflow_engine.get_run(run_id)
        if run is None:
            return None
        return {
            "id": run.id,
            "workflow_name": run.workflow_name,
            "input_text": run.input_text,
            "status": run.status,
            "results": run.results,
            "final_output": run.final_output,
            "started_at": run.started_at,
            "completed_at": run.completed_at,
            "error": run.error,
        }

    def get_workflow_history(self, limit: int = 20) -> list[dict]:
        """Return recent workflow runs, newest first."""
        runs = self.workflow_engine.get_run_history(limit)
        return [
            {
                "id": run.id,
                "workflow_name": run.workflow_name,
                "input_text": run.input_text[:100],
                "status": run.status,
                "step_count": len(run.results),
                "started_at": run.started_at,
                "completed_at": run.completed_at,
                "error": run.error,
            }
            for run in runs
        ]

    def add_workflow(self, name: str, description: str,
                     steps: list[dict]) -> dict:
        """Create a new workflow from step definitions."""
        wf_steps = [
            WorkflowStep(
                agent=s["agent"],
                input_template=s.get("input_template", "{prev_output}"),
                output_key=s.get("output_key"),
            )
            for s in steps
        ]
        try:
            self.workflow_engine.add_workflow(name, description, wf_steps)
            return {"created": True, "name": name}
        except Exception as e:
            return {"error": str(e)}, 400

    def delete_workflow(self, name: str) -> dict:
        """Delete a workflow by name."""
        ok = self.workflow_engine.delete_workflow(name)
        if ok:
            return {"deleted": True, "name": name}
        return {"error": "workflow not found"}, 404

    # ---- V21 Phase 1: API Key Authentication ----

    def generate_api_key(self, name: str) -> dict:
        """Create a new API key. Returns (plain_key, key_data) or error."""
        try:
            plain, key_hash = self.memory.add_api_key(name)
        except Exception as e:
            return {"error": str(e)}, 400
        return {"plain_key": plain, "key_hash": key_hash, "name": name}, 201

    def list_api_keys(self) -> list[dict]:
        """List all API keys (without plaintext values)."""
        return self.memory.list_api_keys()

    def toggle_api_key(self, key_id: int) -> dict:
        """Enable/disable an API key."""
        new_active = self.memory.toggle_api_key(key_id)
        if new_active is None:
            return {"error": "api key not found"}, 404
        return {"active": new_active, "id": key_id}

    def delete_api_key(self, key_id: int) -> dict:
        """Delete an API key by id."""
        ok = self.memory.delete_api_key(key_id)
        if not ok:
            return {"error": "api key not found"}, 404
        return {"deleted": True, "id": key_id}

    def validate_api_key(self, plain_key: str) -> dict | None:
        """Validate a plaintext API key. Returns the key dict if valid and active."""
        return self.memory.validate_api_key(plain_key)

    def get_last_agent(self) -> str | None:
        """Return the name of the last agent that handled a query."""
        return self._last_agent

    def _state_dashboard(self) -> dict:
        """Return a lightweight dashboard-state dict for the HUD widgets."""
        activity = getattr(self, "activity", "idle")

        # Collect dependency health
        deps: dict[str, dict] = {}

        # Brain health (Ollama/OpenRouter/mock)
        try:
            brain_health = self.brain.health()
            deps["brain"] = {
                "online": brain_health.get("online", False),
                "backend": brain_health.get("backend", "unknown"),
                "model_available": brain_health.get("model_available", False),
                "error": brain_health.get("error"),
            }
        except Exception as e:
            deps["brain"] = {
                "online": False,
                "backend": "unknown",
                "model_available": False,
                "error": str(e),
            }

        # Memory store health
        try:
            facts = self.memory.all_facts()
            deps["memory"] = {
                "online": True,
                "facts_count": len(facts),
                "backend": "sqlite",
            }
        except Exception as e:
            deps["memory"] = {
                "online": False,
                "facts_count": 0,
                "backend": "sqlite",
                "error": str(e),
            }

        # Tool registry health
        try:
            reg = getattr(self, "registry", None)
            specs = list(reg.tools.values()) if reg is not None else []
            deps["tools"] = {
                "online": True,
                "tools_count": len(specs),
            }
        except Exception as e:
            deps["tools"] = {
                "online": False,
                "tools_count": 0,
                "error": str(e),
            }

        # Overall health: all deps must be online
        all_online = all(d.get("online", False) for d in deps.values())
        overall_status = "healthy" if all_online else "degraded"

        return {
            "activity": activity,
            "mode": self.mode.value,
            "persona_color": self.persona.color,
            "persona_tagline": self.persona.tagline,
            "link_up": activity != "disconnected",
            "dependencies": deps,
            "overall_status": overall_status,
        }

    # ---- Option B: Plugin / Extension System ----

    def list_plugins(self) -> list[dict]:
        """List registered plugins (tools) with enabled state."""
        try:
            reg = getattr(self, "registry", None)
            specs = list(reg.tools.values()) if reg is not None else []
            return [
                {"name": s.name, "risk": s.risk, "description": s.description, "enabled": True}
                for s in sorted(specs, key=lambda s: (s.risk, s.name))
            ]
        except Exception:
            return []

    def toggle_plugin(self, name: str, action: str) -> dict:
        """Enable or disable a plugin (tool) by name."""
        try:
            reg = getattr(self, "registry", None)
            if reg is None or name not in reg.tools:
                return {"error": "plugin not found"}, 404
            spec = reg.tools[name]
            if action == "disable":
                del reg.tools[name]
                return {"disabled": True, "name": name}
            elif action == "enable":
                # Re-registration would need the original func; keep simple toggle
                return {"error": "re-enable not supported without original spec"}, 400
            else:
                return {"error": "unknown action"}, 400
        except Exception as e:
            return {"error": str(e)}, 500

    def custom_command(self, action: str, name: str, text: str) -> dict:
        """Add or remove a custom slash command (stored as a macro)."""
        try:
            if action == "add":
                self.memory.add_macro(name, text)
                return {"added": True, "name": name, "text": text}
            elif action == "delete":
                gone = self.memory.delete_macro(name)
                return {"deleted": bool(gone), "name": name}
            else:
                return {"error": "unknown action"}, 400
        except Exception as e:
            return {"error": str(e)}, 500

    def configure_webhook(self, action: str, url: str) -> dict:
        """Configure a webhook output URL (stored as a fact)."""
        try:
            if action == "set":
                self.memory.remember("webhook:url", url.strip())
                return {"webhook": url, "set": True}
            elif action == "clear":
                gone = self.memory.forget("webhook:url")
                return {"webhook": None, "cleared": bool(gone)}
            else:
                return {"error": "unknown action"}, 400
        except Exception as e:
            return {"error": str(e)}, 500

