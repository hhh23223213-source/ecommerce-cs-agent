"""OpenAI-compatible LLM adapter (Alibaba Cloud Bailian / qwen4-max).

The client is intentionally narrow: chat completion + embeddings, short timeouts,
one retry, and no logging of secrets. All failures raise `LLMError` so callers can
fall back to deterministic behaviour.
"""

from __future__ import annotations

import time
from typing import Any

import httpx

from ..core.config import settings


class LLMError(RuntimeError):
    """Raised when the upstream model call fails or returns an unusable payload."""


class LLMClient:
    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        embedding_model: str | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
        enabled: bool | None = None,
    ) -> None:
        self.api_key = (api_key if api_key is not None else settings.llm_api_key).strip()
        self.base_url = (base_url or settings.llm_base_url).rstrip("/")
        self.model = model or settings.llm_model
        self.embedding_model = embedding_model or settings.llm_embedding_model
        self.timeout = timeout if timeout is not None else settings.llm_timeout_seconds
        self.max_retries = max_retries if max_retries is not None else settings.llm_max_retries
        self._enabled = enabled if enabled is not None else settings.llm_enabled

    @property
    def enabled(self) -> bool:
        return bool(self._enabled and self.api_key)

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}

    def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not self.enabled:
            raise LLMError("LLM is disabled")
        url = f"{self.base_url}{path}"
        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                response = httpx.post(url, headers=self._headers(), json=payload, timeout=self.timeout)
            except httpx.HTTPError as exc:  # timeout, connection reset, ...
                last_error = exc
                if attempt < self.max_retries:
                    time.sleep(0.4 * (attempt + 1))
                    continue
                raise LLMError(f"upstream request failed: {exc.__class__.__name__}") from exc

            if response.status_code >= 400:
                body = response.text[:200]
                if response.status_code in (429, 500, 502, 503, 504) and attempt < self.max_retries:
                    time.sleep(0.4 * (attempt + 1))
                    last_error = LLMError(f"upstream status {response.status_code}: {body}")
                    continue
                raise LLMError(f"upstream status {response.status_code}: {body}")

            try:
                return response.json()
            except ValueError as exc:
                raise LLMError("upstream returned non-JSON body") from exc
        raise LLMError(str(last_error or "upstream request failed"))

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        max_tokens: int | None = None,
        temperature: float | None = None,
        enable_thinking: bool = False,
    ) -> str:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens or settings.llm_max_tokens_reply,
            "temperature": settings.llm_temperature if temperature is None else temperature,
            "enable_thinking": enable_thinking,
            "stream": False,
        }
        data = self._post("/chat/completions", payload)
        try:
            message = data["choices"][0]["message"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError("unexpected chat completion payload") from exc
        content = message.get("content")
        if isinstance(content, list):  # some gateways return content parts
            content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
        if not isinstance(content, str) or not content.strip():
            raise LLMError("empty model reply")
        return content.strip()

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        payload = {"model": self.embedding_model, "input": texts}
        data = self._post("/embeddings", payload)
        items = data.get("data")
        if not isinstance(items, list) or len(items) != len(texts):
            raise LLMError("unexpected embeddings payload")
        items.sort(key=lambda item: item.get("index", 0))
        vectors: list[list[float]] = []
        for item in items:
            vector = item.get("embedding")
            if not isinstance(vector, list) or not vector:
                raise LLMError("empty embedding vector")
            vectors.append([float(value) for value in vector])
        return vectors


_client = LLMClient()


def get_llm() -> LLMClient:
    return _client


def set_llm(client: LLMClient) -> None:
    """Swap the module-level client (used by tests)."""
    global _client
    _client = client
