"""Built-in evals: deterministic intent checks against an Assistant instance.

Run via: jarvis-ultron --eval   (uses your configured brain; router cases
are brain-independent, so mock brain works and is fast.)
"""
from __future__ import annotations

CASES: list[tuple[str, str]] = [
    ("what time is it", "It is"),
    ("what is 25 times 4", "100"),
    ("switch to ultron", "ULTRON"),
    ("tell me a joke", "Extinction"),
    ("switch to jarvis", "JARVIS"),
    ("remember that my name is EvalUser", "EvalUser"),
    ("what is my name", "EvalUser"),
    ("who are you", "JARVIS"),
    ("help", "Try:"),
    ("search your memory for EvalUser", "EvalUser"),
]


def run_evals(assistant, cases=CASES, verbose: bool = True) -> dict:
    passed = 0
    results = []
    for prompt, expect in cases:
        reply = assistant.handle(prompt, speak=False)
        ok = expect in reply
        passed += int(ok)
        results.append({"prompt": prompt, "expect": expect, "reply": reply, "pass": ok})
        if verbose:
            print(f"[{'PASS' if ok else 'FAIL'}] {prompt!r} -> {reply[:100]!r}")
    summary = {"passed": passed, "total": len(cases), "results": results}
    if verbose:
        print(f"EVALS: {passed}/{len(cases)} passed")
    return summary
