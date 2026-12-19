"""Shared pytest fixtures: mock Hindsight Cloud client so tests never hit live API or local fallback."""
from __future__ import annotations

import os
from types import SimpleNamespace
import pytest


class FakeHindsightClient:
    def __init__(self, base_url: str = "https://api.hindsight.ai", api_key: str = "test-key", timeout: float = 30.0) -> None:
        self.base_url = base_url
        self.api_key = api_key
        self.timeout = timeout
        self.banks: dict[str, dict] = {}
        self.memories: dict[str, list[str]] = {}
        self.closed = False

    def get_version(self) -> SimpleNamespace:
        return SimpleNamespace(version="cloud-mock-1.0")

    def create_bank(self, bank_id: str, name: str | None = None, mission: str | None = None, **kwargs) -> SimpleNamespace:
        self.banks[bank_id] = {"bank_id": bank_id, "name": name, "mission": mission}
        self.memories.setdefault(bank_id, [])
        return SimpleNamespace(bank_id=bank_id)

    def retain(self, bank_id: str, content: str, **kwargs) -> SimpleNamespace:
        self.memories.setdefault(bank_id, []).append(str(content))
        return SimpleNamespace(success=True)

    def recall(self, bank_id: str, query: str, **kwargs) -> SimpleNamespace:
        items = self.memories.get(bank_id, [])
        terms = {w.lower() for w in str(query).split() if len(w) > 2}
        ranked = sorted(items, key=lambda t: sum(term in t.lower() for term in terms), reverse=True)
        return SimpleNamespace(results=[SimpleNamespace(text=t) for t in ranked[:10]])

    def reflect(self, bank_id: str, query: str, **kwargs) -> SimpleNamespace:
        items = self.memories.get(bank_id, [])
        summary = " | ".join(items[-3:]) if items else "No historical memories yet."
        return SimpleNamespace(text=f"Reflection for {bank_id}: {summary}")

    def close(self) -> None:
        self.closed = True


@pytest.fixture(autouse=True)
def mock_hindsight_cloud(monkeypatch):
    from backend.memory import memory

    # Hermetic tests: a developer's real .env provider/AI keys must never leak in.
    for name in list(os.environ):
        if name.startswith(("TAVILY_API", "SERPAPI_API", "YOUTUBE_API", "SEARCHAPI_API", "GOOGLE_TRENDS_API", "AI_", "MANAGED_KEYS_EXPIRES_AT")):
            monkeypatch.delenv(name, raising=False)

    fake = FakeHindsightClient()
    monkeypatch.setenv("HINDSIGHT_API_URL", "https://api.hindsight.ai")
    monkeypatch.setenv("HINDSIGHT_API_KEY", "test-cloud-key")
    monkeypatch.setenv("HINDSIGHT_MODE", "cloud")
    # Tests run against an explicit server-side key; production ignores it.
    monkeypatch.setenv("HINDSIGHT_ALLOW_SERVER_KEY", "1")

    memory.url = "https://api.hindsight.ai"
    memory.api_key = "test-cloud-key"
    memory.mode_setting = "cloud"
    memory._client = fake
    memory._provisioned_banks.clear()
    yield fake
    memory._client = None
    memory._provisioned_banks.clear()
