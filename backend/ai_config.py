from __future__ import annotations

import json
import os
import sqlite3
import urllib.error
import urllib.request
from typing import Any

from .db import path

MASK = "••••••••"
DEFAULT_BASE_URL = "https://api.openai.com/v1"


def _ensure_table() -> None:
    with sqlite3.connect(path()) as db:
        db.execute("CREATE TABLE IF NOT EXISTS ai_config (id INTEGER PRIMARY KEY CHECK (id = 1), provider TEXT NOT NULL, base_url TEXT NOT NULL, model TEXT NOT NULL, api_key TEXT NOT NULL DEFAULT '')")


def get_config() -> dict[str, Any]:
    _ensure_table()
    with sqlite3.connect(path()) as db:
        row = db.execute("SELECT provider, base_url, model, api_key FROM ai_config WHERE id = 1").fetchone()
    if not row:
        return {"provider": "OpenAI-compatible", "base_url": DEFAULT_BASE_URL, "model": "gpt-4o-mini", "api_key": "", "configured": False}
    provider, base_url, model, api_key = row
    return {"provider": provider, "base_url": base_url, "model": model, "api_key": MASK if api_key else "", "configured": bool(api_key and model and base_url)}


def save_config(data: dict[str, str]) -> dict[str, Any]:
    provider = (data.get("provider") or "OpenAI-compatible").strip()[:80]
    base_url = (data.get("base_url") or DEFAULT_BASE_URL).strip().rstrip("/")[:300]
    model = (data.get("model") or "gpt-4o-mini").strip()[:160]
    api_key = data.get("api_key") or ""
    _ensure_table()
    with sqlite3.connect(path()) as db:
        if api_key == MASK:
            current = db.execute("SELECT api_key FROM ai_config WHERE id = 1").fetchone()
            api_key = current[0] if current else ""
        db.execute("INSERT INTO ai_config(id, provider, base_url, model, api_key) VALUES (1, ?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET provider=excluded.provider, base_url=excluded.base_url, model=excluded.model, api_key=excluded.api_key", (provider, base_url, model, api_key))
    return get_config()


def _raw_config() -> dict[str, str]:
    _ensure_table()
    with sqlite3.connect(path()) as db:
        row = db.execute("SELECT provider, base_url, model, api_key FROM ai_config WHERE id = 1").fetchone()
    if not row:
        return {}
    return dict(zip(("provider", "base_url", "model", "api_key"), row))


def _content(document: dict[str, Any]) -> str:
    value = document["choices"][0]["message"]["content"]
    if isinstance(value, list):
        return "".join(part.get("text", "") if isinstance(part, dict) else str(part) for part in value)
    return str(value)


def _response_text(raw: str) -> str:
    raw = raw.lstrip("\\ufeff")
    try:
        return _content(json.loads(raw)).strip()
    except json.JSONDecodeError:
        pass

    texts: list[str] = []
    decoder = json.JSONDecoder()
    position = 0
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith(":"):
            continue
        if line.startswith("data:"):
            line = line[5:].strip()
        if line == "[DONE]":
            continue
        try:
            document = json.loads(line)
        except json.JSONDecodeError:
            continue
        choice = (document.get("choices") or [{}])[0]
        delta = choice.get("delta", {})
        content = delta.get("content") if isinstance(delta, dict) else None
        if content is None and choice.get("message"):
            content = choice["message"].get("content")
        if content is not None:
            texts.append(str(content) if not isinstance(content, list) else "".join(str(part.get("text", "")) for part in content if isinstance(part, dict)))
    if texts:
        return "".join(texts).strip()

    while position < len(raw):
        while position < len(raw) and (raw[position].isspace() or raw[position] in "\\r\\n"):
            position += 1
        if position >= len(raw):
            break
        try:
            document, end = decoder.raw_decode(raw, position)
        except json.JSONDecodeError:
            position = raw.find("{", position + 1)
            if position < 0:
                break
            continue
        choice = (document.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        delta = choice.get("delta") or {}
        content = message.get("content") or delta.get("content")
        if content is not None:
            texts.append(str(content) if not isinstance(content, list) else "".join(str(part.get("text", "")) for part in content if isinstance(part, dict)))
        position = end
    if texts:
        return "".join(texts).strip()
    raise ValueError("provider returned no readable assistant content")


def chat_with_tools(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
    temperature: float = 0.3,
) -> dict[str, Any] | None:
    config = _raw_config()
    if not config.get("api_key") or not config.get("model") or not config.get("base_url"):
        return None
    body: dict[str, Any] = {
        "model": config["model"],
        "messages": messages,
        "temperature": temperature,
    }
    if tools:
        body["tools"] = tools
        body["tool_choice"] = "auto"
    payload = json.dumps(body).encode()
    request = urllib.request.Request(
        f"{config['base_url']}/chat/completions",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {config['api_key']}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            raw = response.read().decode()
        document = json.loads(raw.lstrip("\ufeff"))
        message = (document.get("choices") or [{}])[0].get("message") or {}
        content = message.get("content")
        if isinstance(content, list):
            content = "".join(
                part.get("text", "") if isinstance(part, dict) else str(part)
                for part in content
            )
        return {
            "role": "assistant",
            "content": (content or "").strip() if content is not None else "",
            "tool_calls": message.get("tool_calls") or [],
        }
    except json.JSONDecodeError:
        return {"role": "assistant", "content": _response_text(raw), "tool_calls": []}
    except (urllib.error.URLError, TimeoutError, KeyError, IndexError, ValueError, OSError) as exc:
        raise RuntimeError(f"AI provider request failed: {exc}") from exc


def chat(messages: list[dict[str, str]], temperature: float = 0.3) -> str | None:
    config = _raw_config()
    if not config.get("api_key") or not config.get("model") or not config.get("base_url"):
        return None
    payload = json.dumps({"model": config["model"], "messages": messages, "temperature": temperature}).encode()
    request = urllib.request.Request(f"{config['base_url']}/chat/completions", data=payload, headers={"Content-Type": "application/json", "Authorization": f"Bearer {config['api_key']}"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            raw = response.read().decode()
        return _response_text(raw)
    except (urllib.error.URLError, TimeoutError, KeyError, IndexError, ValueError, OSError) as exc:
        raise RuntimeError(f"AI provider request failed: {exc}") from exc


def status() -> str:
    return "configured" if get_config()["configured"] else "demo"
