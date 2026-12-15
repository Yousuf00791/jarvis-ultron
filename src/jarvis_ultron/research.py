"""Deep-research tool: multi-query web search -> fetch -> brain synthesis.

Read-only (safe risk). With no brain, returns concatenated evidence + sources.
"""
from __future__ import annotations

from .tools import fetch_url_text, web_search


def deep_research(query: str, brain=None, persona=None, opener=None,
                  search_fn=None, fetch_fn=None, max_sources: int = 5) -> str:
    search_fn = search_fn or (lambda q: web_search(q, limit=5, opener=opener))
    fetch_fn = fetch_fn or (lambda u: fetch_url_text(u, max_chars=2500, opener=opener))

    queries = [query, f"{query} overview", f"{query} latest developments"]
    seen: dict[str, str] = {}
    for q in queries:
        try:
            for r in search_fn(q):
                seen.setdefault(r["url"], r.get("title", ""))
        except Exception:
            continue
        if len(seen) >= max_sources * 2:
            break

    blocks: list[str] = []
    sources: list[str] = []
    for url in list(seen)[:max_sources]:
        sources.append(url)
        try:
            text = fetch_fn(url)
        except Exception as e:
            text = f"(fetch failed: {e})"
        blocks.append(f"--- Source: {url} ---\n{text[:1500]}")
    evidence = "\n\n".join(blocks)
    if not evidence:
        return f"I couldn't find useful sources for '{query}'."
    source_list = "\n".join(f"{i+1}. {u}" for i, u in enumerate(sources))

    if brain is not None and persona is not None:
        system = (persona.system_prompt + " You are writing a research brief. "
                  "Synthesize ONLY from the evidence, citing sources as [1], [2]...")
        user = f"Research question: {query}\n\nEvidence:\n{evidence}\n\nSources:\n{source_list}"
        try:
            return brain.complete(system, user, persona.mode)
        except Exception:
            pass
    return f"Evidence for '{query}':\n\n{evidence}\n\nSources:\n{source_list}"
