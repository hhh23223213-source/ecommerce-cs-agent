"""Query/document embeddings with a small in-process cache.

Failures degrade silently to keyword-only retrieval: the service never blocks a chat
turn because the embedding endpoint is unavailable.
"""

from __future__ import annotations

from collections import OrderedDict

from ..agent.llm import LLMClient, LLMError

_CACHE_LIMIT = 256


class EmbeddingService:
    def __init__(self, llm: LLMClient) -> None:
        self.llm = llm
        self._cache: OrderedDict[str, list[float]] = OrderedDict()
        self._failed = False

    def clear(self) -> None:
        self._cache.clear()
        self._failed = False

    def embed_query(self, query: str) -> list[float] | None:
        if not self.llm.enabled or self._failed:
            return None
        key = " ".join(query.split())
        cached = self._cache.get(key)
        if cached is not None:
            self._cache.move_to_end(key)
            return cached
        try:
            vectors = self.llm.embed([key])
        except LLMError:
            return None
        vector = vectors[0]
        self._cache[key] = vector
        while len(self._cache) > _CACHE_LIMIT:
            self._cache.popitem(last=False)
        return vector

    def embed_texts(self, texts: list[str]) -> list[list[float]] | None:
        """Embed a batch of documents; returns None when the provider is unavailable."""
        if not texts:
            return []
        if not self.llm.enabled:
            return None
        try:
            # DashScope-compatible endpoints cap batch size; chunk defensively.
            vectors: list[list[float]] = []
            for start in range(0, len(texts), 10):
                vectors.extend(self.llm.embed(texts[start : start + 10]))
            return vectors
        except LLMError:
            return None
