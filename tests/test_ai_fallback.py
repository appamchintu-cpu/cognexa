"""AI provider fallback across AI_*_2 variants with shared key cooldowns."""
from __future__ import annotations

import io
import json
import urllib.error
import urllib.request

import pytest

from backend import ai_config, api_keys


def _completion(text: str) -> bytes:
    return json.dumps({"choices": [{"message": {"content": text}}]}).encode()


@pytest.fixture(autouse=True)
def _env(monkeypatch, tmp_path, mock_hindsight_cloud):
    monkeypatch.setenv("COGNEXA_DB", str(tmp_path / "ai.db"))
    monkeypatch.setenv("AI_BASE_URL", "https://primary.test/v1")
    monkeypatch.setenv("AI_MODEL", "primary-model")
    monkeypatch.setenv("AI_API_KEY", "pk-1")
    monkeypatch.setenv("AI_BASE_URL_2", "https://secondary.test/v1")
    monkeypatch.setenv("AI_MODEL_2", "secondary-model")
    monkeypatch.setenv("AI_API_KEY_2", "sk-2")
    for idx in (3, 4, 5):
        for name in ("AI_BASE_URL", "AI_MODEL", "AI_API_KEY", "AI_PROVIDER"):
            monkeypatch.delenv(f"{name}_{idx}", raising=False)
    monkeypatch.delenv("AI_PROVIDER_2", raising=False)
    monkeypatch.setenv("AI_PROVIDER", "OpenAI-compatible")
    monkeypatch.setattr(api_keys, "_KEY_COOLDOWNS", {})


class _Response:
    def __init__(self, body: bytes):
        self._body = body

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _install(monkeypatch, behaviour):
    """behaviour(endpoint_host, api_key, model) -> bytes | Exception"""
    calls = []

    def fake_urlopen(request, timeout=None):
        host = request.full_url.split("/")[2]
        auth = request.get_header("Authorization") or ""
        model = json.loads(request.data.decode())["model"]
        calls.append((host, auth.replace("Bearer ", ""), model))
        result = behaviour(host, auth.replace("Bearer ", ""), model)
        if isinstance(result, Exception):
            raise result
        return _Response(result)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    return calls


def _http_error(code: int, host: str) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(host, code, "err", {}, io.BytesIO(b'{"error":"nope"}'))


def test_429_rotates_to_second_endpoint_and_cools_primary(monkeypatch):
    def behaviour(host, key, model):
        if host == "primary.test":
            return _http_error(429, host)
        return _completion("from secondary")

    calls = _install(monkeypatch, behaviour)
    assert ai_config.chat([{"role": "user", "content": "hi"}]) == "from secondary"
    assert calls == [
        ("primary.test", "pk-1", "primary-model"),
        ("secondary.test", "sk-2", "secondary-model"),
    ]
    assert api_keys.is_key_cooling("AI_API_KEY", "pk-1")

    # While primary is cooling, the next call goes straight to the secondary.
    calls2 = _install(monkeypatch, lambda host, key, model: _completion("second call"))
    assert ai_config.chat([{"role": "user", "content": "again"}]) == "second call"
    assert calls2 == [("secondary.test", "sk-2", "secondary-model")]


@pytest.mark.parametrize("code", [401, 402, 403])
def test_auth_and_billing_errors_rotate(monkeypatch, code):
    calls = _install(
        monkeypatch,
        lambda host, key, model: _http_error(code, host) if host == "primary.test" else _completion("ok"),
    )
    assert ai_config.chat([{"role": "user", "content": "hi"}]) == "ok"
    assert [c[0] for c in calls] == ["primary.test", "secondary.test"]
    # unique key so each parameterized case starts with a fresh cooldown
    api_keys._KEY_COOLDOWNS.pop(("AI_API_KEY", "pk-1"), None)


def test_timeout_rotates_to_second_endpoint(monkeypatch):
    calls = _install(
        monkeypatch,
        lambda host, key, model: TimeoutError("timed out") if host == "primary.test" else _completion("after timeout"),
    )
    assert ai_config.chat([{"role": "user", "content": "hi"}]) == "after timeout"
    assert ai_keys_cooling("pk-1")


def ai_keys_cooling(key: str) -> bool:
    return api_keys.is_key_cooling("AI_API_KEY", key)


def test_non_retryable_400_does_not_fall_back(monkeypatch):
    calls = _install(monkeypatch, lambda host, key, model: _http_error(400, host))
    with pytest.raises(RuntimeError, match="HTTP 400"):
        ai_config.chat([{"role": "user", "content": "hi"}])
    assert len(calls) == 1


def test_all_endpoints_failing_raises_last_error(monkeypatch):
    _install(monkeypatch, lambda host, key, model: _http_error(401, host))
    with pytest.raises(RuntimeError, match="HTTP 401"):
        ai_config.chat([{"role": "user", "content": "hi"}])


def test_chat_with_tools_falls_back(monkeypatch):
    payload = json.dumps({
        "choices": [{"message": {"content": "", "tool_calls": [
            {"id": "t1", "type": "function", "function": {"name": "search", "arguments": "{}"}}
        ]}}]
    }).encode()

    def behaviour(host, key, model):
        return _http_error(429, host) if host == "primary.test" else payload

    calls = _install(monkeypatch, behaviour)
    result = ai_config.chat_with_tools([{"role": "user", "content": "hi"}], tools=[{"type": "function"}])
    assert result["tool_calls"][0]["function"]["name"] == "search"
    assert [c[0] for c in calls] == ["primary.test", "secondary.test"]


def test_byok_request_key_never_falls_back_to_server_key(monkeypatch):
    calls = _install(monkeypatch, lambda host, key, model: _http_error(401, host) if key == "user-bad" else _completion("server"))
    token = api_keys.set_request_keys({"AI_API_KEY": "user-bad"})
    try:
        with pytest.raises(RuntimeError, match="HTTP 401"):
            ai_config.chat([{"role": "user", "content": "hi"}])
    finally:
        api_keys.reset_request_keys(token)
    assert calls == [("primary.test", "user-bad", "primary-model")]


def test_5xx_rotates_to_second_model(monkeypatch):
    calls = _install(
        monkeypatch,
        lambda host, key, model: _http_error(500, host) if host == "primary.test" else _completion("from backup"),
    )
    assert ai_config.chat([{"role": "user", "content": "hi"}]) == "from backup"
    assert [(c[0], c[2]) for c in calls] == [
        ("primary.test", "primary-model"),
        ("secondary.test", "secondary-model"),
    ]


def test_numbered_provider_is_read_for_fallback(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER_2", "nvidia")
    endpoints = ai_config._ai_endpoints()
    assert [(ep["provider"], ep["model"]) for ep in endpoints] == [
        ("OpenAI-compatible", "primary-model"),
        ("nvidia", "secondary-model"),
    ]
