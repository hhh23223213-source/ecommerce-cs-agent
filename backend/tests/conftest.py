"""Shared pytest fixtures: isolated SQLite database per test + dependency overrides."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.agent.llm import LLMClient, LLMError, set_llm  # noqa: E402
from app.core.db import Base, get_db  # noqa: E402
from app.main import app as fastapi_app  # noqa: E402
from app.seed import seed_database  # noqa: E402


class FakeLLM(LLMClient):
    """Deterministic stand-in for the real LLM client (used by LLM-layer tests)."""

    def __init__(self, chat_responses: list[str] | None = None, *, enabled: bool = True, fail: bool = False):
        super().__init__(api_key="test-key", base_url="http://llm.invalid/v1", enabled=enabled, max_retries=0)
        self.chat_responses = list(chat_responses or [])
        self.fail = fail
        self.calls: list[list[dict[str, str]]] = []

    def chat(self, messages, *, max_tokens=None, temperature=None, enable_thinking=False):  # type: ignore[override]
        self.calls.append(messages)
        if self.fail:
            raise LLMError("simulated upstream outage")
        if not self.chat_responses:
            raise LLMError("no scripted response")
        return self.chat_responses.pop(0)

    def embed(self, texts):  # type: ignore[override]
        if self.fail:
            raise LLMError("simulated embedding outage")
        # Cheap deterministic vectors: hashed bag of characters, normalised.
        vectors = []
        for text in texts:
            vector = [0.0] * 16
            for index, char in enumerate(text):
                vector[(ord(char) + index) % 16] += 1.0
            vectors.append(vector)
        return vectors


@pytest.fixture(autouse=True)
def _disable_real_llm():
    """Every test runs without touching the network unless it swaps in a FakeLLM."""
    set_llm(LLMClient(enabled=False))
    yield
    set_llm(LLMClient(enabled=False))


@pytest.fixture()
def db_session(tmp_path):
    url = f"sqlite:///{(tmp_path / 'test.db').as_posix()}"
    from sqlalchemy import create_engine

    engine = create_engine(url, connect_args={"check_same_thread": False}, future=True)
    Base.metadata.create_all(bind=engine)
    TestSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    session = TestSession()
    seed_database(session, embed=False, reset_schema=False)
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def client(db_session):
    import app.main as main_module

    def _override_get_db():
        yield db_session

    # Keep the startup hook away from the developer's real database file.
    original_ensure_seeded = main_module._ensure_seeded
    main_module._ensure_seeded = lambda: None
    fastapi_app.dependency_overrides[get_db] = _override_get_db
    db_session.expire_all()
    with TestClient(fastapi_app) as test_client:
        db_session.expire_all()
        yield test_client
    fastapi_app.dependency_overrides.clear()
    main_module._ensure_seeded = original_ensure_seeded


def auth_header(client: TestClient, role: str) -> dict[str, str]:
    response = client.post("/api/v1/auth/demo-session", json={"role": role})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['accessToken']}"}


def active_conversation(client: TestClient, headers: dict[str, str]) -> dict:
    response = client.get("/api/v1/chat/sessions/active", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def send_chat(client: TestClient, headers: dict[str, str], conversation_id: str, text: str, **extra) -> dict:
    response = client.post(
        f"/api/v1/chat/sessions/{conversation_id}/messages", headers=headers, json={"text": text, **extra}
    )
    assert response.status_code == 200, response.text
    return response.json()
