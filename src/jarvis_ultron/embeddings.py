"""Text embedders for semantic memory search.

- HashEmbedder: offline deterministic hashing of word+char n-grams (256-dim).
  Not true semantics, but works with zero downloads and ranks keyword-ish
  paraphrases better than nothing. Default.
- OllamaEmbedder: real neural embeddings via local Ollama
  (pull first: `ollama pull nomic-embed-text`).
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import urllib.request


def cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


class HashEmbedder:
    name = "hash-256"

    def __init__(self, dim: int = 256):
        self.dim = dim

    def embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        tokens = re.findall(r"[a-z0-9]+", text.lower())
        grams = list(tokens)
        for t in tokens:
            for i in range(max(0, len(t) - 2)):
                grams.append(t[i:i + 3])
        for g in grams:
            h = int(hashlib.md5(g.encode()).hexdigest(), 16)
            idx = h % self.dim
            vec[idx] += 1.0 if (h // self.dim) % 2 == 0 else -0.5
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]


class OllamaEmbedder:
    def __init__(self, base: str = "http://127.0.0.1:11434", model: str = "nomic-embed-text"):
        self.base = base.rstrip("/")
        self.model = model
        self.name = model

    def embed(self, text: str) -> list[float]:
        payload = json.dumps({"model": self.model, "input": text}).encode()
        req = urllib.request.Request(f"{self.base}/api/embed", data=payload,
                                     headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310 - local Ollama
                data = json.loads(resp.read())
        except Exception as e:
            raise RuntimeError(f"Ollama embeddings unavailable ({e}). Pull the model: ollama pull {self.model}") from e
        emb = data.get("embeddings") or []
        if not emb:
            raise RuntimeError("Ollama returned no embeddings")
        return [float(x) for x in emb[0]]


def get_embedder(kind: str, base: str, model: str):
    return OllamaEmbedder(base, model) if (kind or "").lower() == "ollama" else HashEmbedder()
