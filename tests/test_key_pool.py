"""Key-pool rotation, expiry, DB-path precedence and BYOK cache isolation."""
from __future__ import annotations

import pytest

from backend import api_keys
from backend.search_service import TavilySearchService, SearchProviderError


def _clean_env(monkeypatch, tmp_path, name="pool.db"):
    monkeypatch.setenv("COGNEXA_DB", str(tmp_path / name))
    monkeypatch.delenv("MARKETMIND_DB", raising=False)
    monkeypatch.delenv("MANAGED_KEYS_EXPIRES_AT", raising=False)
    for var in ("TAVILY_API_KEY", "TAVILY_API_KEYS", "TAVILY_API_KEY_2", "TAVILY_API_KEY_3",
                "TAVILY_API_KEY_4", "TAVILY_API_KEY_5", "HINDSIGHT_API_KEY"):
        monkeypatch.delenv(var, raising=False)


def test_pool_orders_rotation_and_cools_failed_key(monkeypatch, tmp_path):
    _clean_env(monkeypatch, tmp_path)
    monkeypatch.setenv("TAVILY_API_KEYS", "k1, k2")
    monkeypatch.setenv("TAVILY_API_KEY_2", "k3")

    assert api_keys.get_credential_pool("TAVILY_API_KEY") == ["k1", "k2", "k3"]

    api_keys.mark_key_failed("TAVILY_API_KEY", "k1", 429)
    # cooled key is skipped while healthy ones remain
    assert api_keys.get_credential_pool("TAVILY_API_KEY") == ["k2", "k3"]

    api_keys.mark_key_failed("TAVILY_API_KEY", "k2", 401)
    api_keys.mark_key_failed("TAVILY_API_KEY", "k3", 402)
    # all cooling down: still returned so the caller surfaces the real upstream error
    assert set(api_keys.get_credential_pool("TAVILY_API_KEY")) == {"k1", "k2", "k3"}


def test_managed_keys_expire_while_byok_request_key_survives(monkeypatch, tmp_path):
    _clean_env(monkeypatch, tmp_path)
    monkeypatch.setenv("TAVILY_API_KEYS", "k1")
    monkeypatch.setenv("MANAGED_KEYS_EXPIRES_AT", "2020-01-01T00:00:00Z")
    assert api_keys.managed_keys_active() is False
    assert api_keys.get_credential_pool("TAVILY_API_KEY") == []

    token = api_keys.set_request_keys({"HINDSIGHT_API_KEY": "user-key"})
    try:
        assert api_keys.get_credential_pool("HINDSIGHT_API_KEY") == ["user-key"]
        assert api_keys.get_credential_pool("TAVILY_API_KEY") == []
    finally:
        api_keys.reset_request_keys(token)


def test_database_path_prefers_cognexa_db(monkeypatch, tmp_path):
    monkeypatch.setenv("MARKETMIND_DB", str(tmp_path / "legacy.db"))
    monkeypatch.setenv("COGNEXA_DB", str(tmp_path / "new.db"))
    assert api_keys.db_path().name == "new.db"
    monkeypatch.delenv("COGNEXA_DB")
    assert api_keys.db_path().name == "legacy.db"


def test_search_uses_fallback_key_and_never_caches_byok(monkeypatch, tmp_path):
    _clean_env(monkeypatch, tmp_path)
    monkeypatch.setenv("TAVILY_API_KEYS", "bad, good")

    calls = []

    class FakeClient:
        def __init__(self, api_key):
            self.api_key = api_key

        def search(self, **kwargs):
            calls.append(self.api_key)
            if self.api_key == "bad":
                raise RuntimeError("401 Unauthorized")
            return {"results": [{"url": "https://x.test", "title": "x", "content": "c"}]}

    monkeypatch.setattr("backend.search_service.TavilyClient", FakeClient)
    svc = TavilySearchService()
    res = svc.search_web("cake offer")
    assert res["results"][0]["url"] == "https://x.test"
    assert calls[:2] == ["bad", "good"]  # rotated after a 401

    # BYOK result must not read or seed the shared cache
    token = api_keys.set_request_keys({"TAVILY_API_KEY": "user-key"})
    try:
        svc.search_web("byok only query")
        assert all("byok only query" not in str(k) for k in svc._cache)
    finally:
        api_keys.reset_request_keys(token)
