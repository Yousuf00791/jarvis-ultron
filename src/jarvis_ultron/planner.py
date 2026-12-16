"""Multi-step planner: brain -> JSON tool steps -> gated execution.

The brain only *proposes* steps; execution goes through
Assistant.execute_tool, so persona approval policy still applies and
planning stops at the first step that needs spoken approval.
"""
from __future__ import annotations

import json
import re


def extract_steps(text: str) -> list[dict]:
    """Extract a JSON list of {tool, args} steps from model output."""
    candidates = []
    fenced = re.search(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
    if fenced:
        candidates.append(fenced.group(1))
    start = text.find("[")
    end = text.rfind("]")
    if 0 <= start < end:
        candidates.append(text[start:end + 1])
    for cand in candidates:
        try:
            data = json.loads(cand)
        except (ValueError, json.JSONDecodeError):
            continue
        if isinstance(data, list):
            steps = []
            for item in data:
                if isinstance(item, dict) and item.get("tool"):
                    args = item.get("args") or {}
                    steps.append({"tool": str(item["tool"]), "args": args if isinstance(args, dict) else {}})
            return steps
    return []


class Planner:
    MAX_STEPS = 6

    def plan(self, task: str, assistant) -> list[dict]:
        tools = "\n".join(
            f"- {name} ({spec.risk}): {spec.description}"
            for name, spec in sorted(assistant.registry.tools.items())
        )
        system = (
            assistant.persona.system_prompt
            + " You are a planner. Reply with ONLY a JSON list of steps, "
            'e.g. [{"tool": "system_info", "args": {}}]. Use only these tools:\n' + tools
        )
        raw = assistant.brain.complete(system, f"Task: {task}", assistant.mode)
        return extract_steps(raw)[: self.MAX_STEPS]

    def execute(self, task: str, assistant) -> str:
        steps = self.plan(task, assistant)
        if not steps:
            # No valid plan: fall back to a direct brain answer.
            system = assistant.persona.system_prompt
            return assistant.brain.complete(system, task, assistant.mode)
        lines = [f"Plan ({len(steps)} steps):"]
        for i, step in enumerate(steps, 1):
            name, args = step["tool"], step["args"]
            if name not in assistant.registry.tools:
                lines.append(f"{i}. {name}: skipped (unknown tool)")
                continue
            out = assistant.execute_tool(name, args)
            lines.append(f"{i}. {name}: {out}")
            if assistant._pending is not None:
                lines.append("Stopped: a step needs approval — say 'approve' to continue it.")
                break
        return "\n".join(lines)
