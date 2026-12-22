"""Multi-agent orchestrator for V18 Phase 3.

Replaces the single brain.complete() fallback with a team of specialist agents:
- RouterAgent: classifies user intent into a domain
- ResearchAgent: fact-finding, research, documentation queries
- CodeAgent: file operations, shell commands, git, system tasks
- AutomationAgent: reminders, jobs, webhooks, service management
- GeneralAgent: default conversational fallback

Each agent exposes can_handle(text) -> confidence (0-1) and run(text, ctx) -> AgentResult.
The orchestrator runs the router, picks the highest-confidence specialist, and
returns a synthesized reply tagged with the agent that handled it.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Optional

from .memory import MemoryStore


@dataclass
class AgentResult:
    """Result from a single agent run."""
    text: str
    agent: str
    confidence: float
    reasoning: str = ""
    tools_used: list[str] = field(default_factory=list)
    duration_ms: float = 0.0
    reasoning_trace: str = ""
    pending_tools: list[dict] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)


class BaseAgent:
    """Base class for specialist agents."""

    name: str = "base"
    description: str = ""

    def can_handle(self, text: str) -> float:
        """Return confidence 0.0-1.0 that this agent can handle the text."""
        return 0.0

    def run(self, text: str, ctx: dict) -> AgentResult:
        """Handle the text and return a result. Subclasses override."""
        raise NotImplementedError

    def _brain(self, ctx: dict, system: str, user: str) -> str:
        """Call the brain through the assistant context."""
        assistant = ctx.get("assistant")
        if assistant is None:
            return "[no assistant context]"
        try:
            return assistant.brain.complete(system, user, assistant.mode)
        except Exception as e:
            return f"[agent brain error: {e}]"


# --------------------------------------------------------------------------- #
# Router Agent — classifies intent
# --------------------------------------------------------------------------- #

_ROUTE_PATTERNS = {
    "research": [
        r"\b(research|lookup|find|search|what is|who is|when|where|why|how|summarize|explain|tell me about)\b",
        r"\b(documentation|manual|guide|tutorial|reference)\b",
        r"\b(news|headline|current|latest|recent)\b",
    ],
    "code": [
        r"\b(code|script|function|class|bug|fix|debug|refactor|implement|write|python|javascript|typescript|html|css|sql|shell|bash|git|commit|push|pull|merge|deploy)\b",
        r"\b(file|read|write|edit|create|delete|directory|folder|path)\b",
        r"\b(command|run|execute|terminal|cli|subprocess)\b",
    ],
    "automation": [
        r"\b(remind|reminder|schedule|job|cron|timer|alarm|notify|notification|webhook|plugin|service|tool|approve|deny)\b",
        r"\b(every|daily|weekly|monthly|at |in |after |before )\b",
        r"\b(automate|workflow|pipeline|trigger|webhook)\b",
    ],
}


class RouterAgent(BaseAgent):
    """Classifies user intent into a domain with confidence."""

    name = "router"
    description = "Routes queries to the appropriate specialist agent"

    def can_handle(self, text: str) -> float:
        # Router always handles everything (it's the dispatcher)
        return 1.0

    def route(self, text: str) -> tuple[str, float]:
        """Return (domain, confidence) for the best matching domain."""
        low = text.lower()
        scores: dict[str, float] = {}
        for domain, patterns in _ROUTE_PATTERNS.items():
            score = 0.0
            for pat in patterns:
                if re.search(pat, low):
                    score += 0.25
            scores[domain] = min(score, 1.0)
        if not any(scores.values()):
            return "general", 0.0
        best = max(scores, key=scores.get)
        return best, scores[best]

    def run(self, text: str, ctx: dict) -> AgentResult:
        domain, conf = self.route(text)
        return AgentResult(
            text=domain,
            agent=self.name,
            confidence=conf,
            reasoning=f"routed to {domain} domain (confidence {conf:.2f})",
        )


# --------------------------------------------------------------------------- #
# Research Agent — fact-finding and research
# --------------------------------------------------------------------------- #

class ResearchAgent(BaseAgent):
    """Handles research, fact-finding, documentation, and explanation queries."""

    name = "research"
    description = "Researches facts, summarizes documents, answers questions"

    def can_handle(self, text: str) -> float:
        low = text.lower()
        research_markers = [
            "what is", "who is", "when", "where", "why", "how",
            "research", "lookup", "find", "search", "summarize",
            "explain", "tell me about", "documentation", "guide",
            "news", "latest", "current", "recent",
        ]
        hits = sum(1 for m in research_markers if m in low)
        return min(hits * 0.2, 0.9)

    def run(self, text: str, ctx: dict) -> dict:
        start = time.time()
        system = (
            "You are a research assistant. Answer factually, cite reasoning, "
            "and be concise. If you don't know, say so. "
            "Context from memory: {facts}"
        )
        facts = ctx.get("facts", "")
        user = f"Research question: {text}"
        if facts:
            user = f"Known facts: {facts}\n\n{user}"
        reply = self._brain(ctx, system.format(facts=facts), user)
        return AgentResult(
            text=reply,
            agent=self.name,
            confidence=0.8,
            reasoning="research agent: fact-finding query",
            duration_ms=(time.time() - start) * 1000,
        )


# --------------------------------------------------------------------------- #
# Code Agent — file operations, shell, system tasks
# --------------------------------------------------------------------------- #

class CodeAgent(BaseAgent):
    """Handles code, file operations, shell commands, and system tasks."""

    name = "code"
    description = "Writes code, reads/writes files, runs shell commands, debugs"

    def can_handle(self, text: str) -> float:
        low = text.lower()
        code_markers = [
            "code", "script", "function", "class", "bug", "fix", "debug",
            "refactor", "implement", "write", "python", "javascript",
            "file", "read", "write", "edit", "create", "delete",
            "command", "run", "execute", "terminal", "git",
        ]
        hits = sum(1 for m in code_markers if m in low)
        return min(hits * 0.15, 0.9)

    def run(self, text: str, ctx: dict) -> dict:
        start = time.time()
        system = (
            "You are a coding assistant. Help with code, file operations, "
            "shell commands, and system tasks. Be precise and safe. "
            "If a tool call is needed, describe what to run. "
            "Context: {facts}"
        )
        facts = ctx.get("facts", "")
        user = f"Coding task: {text}"
        if facts:
            user = f"Known facts: {facts}\n\n{user}"
        reply = self._brain(ctx, system.format(facts=facts), user)
        return AgentResult(
            text=reply,
            agent=self.name,
            confidence=0.8,
            reasoning="code agent: development task",
            duration_ms=(time.time() - start) * 1000,
        )


# --------------------------------------------------------------------------- #
# Automation Agent — reminders, jobs, webhooks, services
# --------------------------------------------------------------------------- #

class AutomationAgent(BaseAgent):
    """Handles reminders, scheduled jobs, webhooks, plugins, and service management."""

    name = "automation"
    description = "Manages reminders, scheduled jobs, webhooks, plugins, services"

    def can_handle(self, text: str) -> float:
        low = text.lower()
        auto_markers = [
            "remind", "reminder", "schedule", "job", "cron", "timer",
            "notify", "notification", "webhook", "plugin", "service",
            "tool", "approve", "deny", "every", "daily", "weekly",
            "automate", "workflow", "trigger",
        ]
        hits = sum(1 for m in auto_markers if m in low)
        return min(hits * 0.15, 0.9)

    def run(self, text: str, ctx: dict) -> dict:
        start = time.time()
        system = (
            "You are an automation assistant. Help with reminders, scheduled "
            "jobs, webhooks, plugins, tools, and service management. "
            "Be concise and action-oriented. Context: {facts}"
        )
        facts = ctx.get("facts", "")
        user = f"Automation task: {text}"
        if facts:
            user = f"Known facts: {facts}\n\n{user}"
        reply = self._brain(ctx, system.format(facts=facts), user)
        return AgentResult(
            text=reply,
            agent=self.name,
            confidence=0.8,
            reasoning="automation agent: system task",
            duration_ms=(time.time() - start) * 1000,
        )


# --------------------------------------------------------------------------- #
# General Agent — default conversational fallback
# --------------------------------------------------------------------------- #

class GeneralAgent(BaseAgent):
    """Default conversational agent for queries that don't match a specialty."""

    name = "general"
    description = "General conversation and fallback"

    def can_handle(self, text: str) -> float:
        return 0.5  # always a viable fallback

    def run(self, text: str, ctx: dict) -> dict:
        start = time.time()
        system = "{facts}"
        facts = ctx.get("facts", "")
        user = text
        if facts:
            system = system.replace("{facts}", f"Known facts: {facts}\n")
        reply = self._brain(ctx, system, user)
        return AgentResult(
            text=reply,
            agent=self.name,
            confidence=0.5,
            reasoning="general agent: conversational fallback",
            duration_ms=(time.time() - start) * 1000,
        )


# --------------------------------------------------------------------------- #
# Orchestrator — routes and dispatches
# --------------------------------------------------------------------------- #

class Orchestrator:
    """Multi-agent supervisor: routes user input to the best specialist agent."""

    def __init__(self):
        self.router = RouterAgent()
        self.agents: dict[str, BaseAgent] = {
            "research": ResearchAgent(),
            "code": CodeAgent(),
            "automation": AutomationAgent(),
            "general": GeneralAgent(),
        }
        self._history: dict[str, list[AgentResult]] = {
            name: [] for name in self.agents
        }
        self._pending_tools: dict[str, list[dict]] = {
            name: [] for name in self.agents
        }
        self._max_history: int = 50

    def orchestrate(self, text: str, ctx: dict) -> AgentResult:
        """Route text to the best agent and return its result."""
        # Let the router classify
        route_result = self.router.run(text, ctx)
        domain = route_result.text
        route_conf = route_result.confidence

        # Pick the best agent for the domain
        agent = self.agents.get(domain, self.agents["general"])

        # If router confidence is low, use general agent
        if route_conf < 0.3:
            agent = self.agents["general"]

        result = agent.run(text, ctx)
        # Annotate with routing info
        result.reasoning = f"router → {domain} ({route_conf:.2f}) · {result.reasoning}"
        result.timestamp = time.time()

        # Store in per-agent history
        agent_name = result.agent
        if agent_name not in self._history:
            self._history[agent_name] = []
        self._history[agent_name].append(result)
        if len(self._history[agent_name]) > self._max_history:
            self._history[agent_name] = self._history[agent_name][-self._max_history:]

        return result

    def get_agent_history(self, agent_name: str, limit: int = 20) -> list[AgentResult]:
        """Return recent results for a specific agent."""
        return self._history.get(agent_name, [])[-limit:]

    def get_all_agent_history(self) -> dict[str, list[AgentResult]]:
        """Return recent results for all agents."""
        return {name: hist[-10:] for name, hist in self._history.items()}

    def add_pending_tool(self, agent_name: str, tool_name: str, args: dict,
                         reason: str) -> str:
        """Register a pending tool approval for an agent. Returns a pending id."""
        import uuid
        pending_id = str(uuid.uuid4())[:8]
        entry = {
            "id": pending_id,
            "agent": agent_name,
            "tool": tool_name,
            "args": args,
            "reason": reason,
            "timestamp": time.time(),
            "status": "pending",
        }
        if agent_name not in self._pending_tools:
            self._pending_tools[agent_name] = []
        self._pending_tools[agent_name].append(entry)
        return pending_id

    def get_pending_tools(self, agent_name: str | None = None) -> list[dict]:
        """Return pending tool approvals, optionally filtered by agent."""
        if agent_name:
            return [t for t in self._pending_tools.get(agent_name, [])
                    if t["status"] == "pending"]
        return [t for hist in self._pending_tools.values()
                for t in hist if t["status"] == "pending"]

    def approve_tool(self, pending_id: str) -> bool:
        """Approve a pending tool by id."""
        for hist in self._pending_tools.values():
            for t in hist:
                if t["id"] == pending_id:
                    t["status"] = "approved"
                    return True
        return False

    def deny_tool(self, pending_id: str) -> bool:
        """Deny a pending tool by id."""
        for hist in self._pending_tools.values():
            for t in hist:
                if t["id"] == pending_id:
                    t["status"] = "denied"
                    return True
        return False

    def get_agent_detail(self, agent_name: str) -> dict | None:
        """Return detailed info for a single agent including history and pending tools."""
        if agent_name not in self.agents and agent_name != "router":
            return None
        agent = self.agents.get(agent_name)
        history = self.get_agent_history(agent_name, limit=20)
        pending = self.get_pending_tools(agent_name)
        return {
            "name": agent_name,
            "description": agent.description if agent else "Routes queries to specialist agents",
            "total_handled": len(self._history.get(agent_name, [])),
            "recent_history": [
                {
                    "ts": r.timestamp,
                    "text": r.text[:200],
                    "confidence": r.confidence,
                    "reasoning": r.reasoning,
                    "tools_used": r.tools_used,
                    "duration_ms": r.duration_ms,
                }
                for r in history
            ],
            "pending_tools": pending,
        }



# Singleton
_orchestrator: Optional[Orchestrator] = None


def get_orchestrator() -> Orchestrator:
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = Orchestrator()
    return _orchestrator
