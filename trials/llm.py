"""The two outside services, each behind one small interface: a chat model and an embedder."""
from __future__ import annotations

import hashlib
import math
import os
import re
from typing import Protocol

import httpx


class LLMClient(Protocol):
    def complete(self, system: str, user: str) -> str: ...


class Embedder(Protocol):
    name: str
    dim: int
    min_score: float  # below this cosine similarity a chunk does not count as relevant

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class OpenAICompatible:
    """Any endpoint that speaks the OpenAI chat format, our own model router included."""

    def __init__(self, base_url: str, api_key: str, model: str, client: httpx.Client | None = None):
        self._url, self._model = base_url.rstrip("/") + "/chat/completions", model
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self._http = client or httpx.Client(timeout=60)

    def complete(self, system: str, user: str) -> str:
        r = self._http.post(self._url, headers=self._headers, json={
            "model": self._model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        })
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"] or ""


class AnthropicMessages:
    """Anthropic's own message format: the second provider behind the same interface."""

    def __init__(self, base_url: str, api_key: str, model: str, client: httpx.Client | None = None, max_tokens: int = 1024):
        self._url, self._model, self._max = base_url.rstrip("/") + "/v1/messages", model, max_tokens
        self._headers = {"x-api-key": api_key, "anthropic-version": "2023-06-01"}
        self._http = client or httpx.Client(timeout=60)

    def complete(self, system: str, user: str) -> str:
        r = self._http.post(self._url, headers=self._headers, json={
            "model": self._model, "max_tokens": self._max, "system": system, "messages": [{"role": "user", "content": user}],
        })
        r.raise_for_status()
        return "".join(b.get("text", "") for b in r.json()["content"] if b.get("type") == "text")


def count_tokens(text: str) -> int:
    """About four characters a token. An estimate for the trace, not a bill."""
    return (len(text) + 3) // 4


class OpenAICompatibleEmbedder:
    def __init__(self, base_url: str, api_key: str, model: str, dim: int, min_score: float, client: httpx.Client | None = None):
        self._url, self.name, self.dim, self.min_score = base_url.rstrip("/") + "/embeddings", model, dim, min_score
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self._http = client or httpx.Client(timeout=60)

    def embed(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for i in range(0, len(texts), 64):
            r = self._http.post(self._url, headers=self._headers, json={"model": self.name, "input": texts[i : i + 64]})
            r.raise_for_status()
            out += [d["embedding"] for d in sorted(r.json()["data"], key=lambda d: d["index"])]
        if len(out) != len(texts) or any(len(v) != self.dim for v in out):
            raise ValueError(f"{self.name}: expected {len(texts)} vectors of {self.dim} numbers")
        return out


_STOP = set("a an and any are as at be by do does for from how i in into is it its me my of on or our show tell than that the their there these this to trial trials study studies us was we what when which who why will with you your phase recruiting completed participants patients".split())


class HashEmbedder:
    """Word hashing, no network: for tests and for running the app without an embedding key. It matches
    shared words, not meaning, so on its own it never makes a record relevant: the word match in retrieve.py does."""

    name, dim, min_score = "hash-words-v1", 512, 2.0

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._one(t) for t in texts]

    def _one(self, text: str) -> list[float]:
        v = [0.0] * self.dim
        for w in re.findall(r"[a-z0-9]+", text.lower()):
            if w in _STOP:
                continue
            h = int.from_bytes(hashlib.blake2b(w.encode(), digest_size=8).digest(), "big")
            v[h % self.dim] += 1.0 if h >> 63 else -1.0
        # Damp repeats, so a long text that says one word forty times does not win on that word.
        v = [math.copysign(math.log1p(abs(x)), x) for x in v]
        norm = math.sqrt(sum(x * x for x in v))
        return [x / norm for x in v] if norm else [1.0 / math.sqrt(self.dim)] * self.dim


PROVIDERS = {"openai": OpenAICompatible, "anthropic": AnthropicMessages}


def llm_from_env() -> LLMClient | None:
    url, key, model = (os.environ.get(k) for k in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL"))
    if not (url and key and model):
        return None
    kind = os.environ.get("LLM_PROVIDER", "openai")
    if kind not in PROVIDERS:
        raise ValueError(f"LLM_PROVIDER must be one of: {', '.join(PROVIDERS)}")
    return PROVIDERS[kind](url, key, model)


def embedder_from_env() -> Embedder:
    url, key, model = (os.environ.get(k) for k in ("EMBED_BASE_URL", "EMBED_API_KEY", "EMBED_MODEL"))
    if not (url and key and model):
        return HashEmbedder()
    return OpenAICompatibleEmbedder(url, key, model, int(os.environ.get("EMBED_DIM", "1536")), float(os.environ.get("EMBED_MIN_SCORE", "0.3")))
