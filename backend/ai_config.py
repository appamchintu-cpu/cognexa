from __future__ import annotations

import json
import os
import re
import sqlite3
import urllib.error
import urllib.request
from typing import Any, Callable

from .db import path
from . import api_keys

MASK = "••••••••"
DEFAULT_BASE_URL = "https://api.openai.com/v1"


def _ensure_table() -> None:
    with sqlite3.connect(path()) as db:
        db.execute("CREATE TABLE IF NOT EXISTS ai_config (id INTEGER PRIMARY KEY CHECK (id = 1), provider TEXT NOT NULL, base_url TEXT NOT NULL, model TEXT NOT NULL, api_key TEXT NOT NULL DEFAULT '')")


def _resolve_server_config() -> dict[str, str]:
    """Server-wide AI config: env vars (deployment) override the SQLite row."""
    config = {"provider": "OpenAI-compatible", "base_url": DEFAULT_BASE_URL, "model": "gpt-4o-mini", "api_key": ""}
    _ensure_table()
    with sqlite3.connect(path()) as db:
        row = db.execute("SELECT provider, base_url, model, api_key FROM ai_config WHERE id = 1").fetchone()
    if row:
        config.update(dict(zip(("provider", "base_url", "model", "api_key"), row)))
    for key, env_name in (("provider", "AI_PROVIDER"), ("base_url", "AI_BASE_URL"), ("model", "AI_MODEL"), ("api_key", "AI_API_KEY")):
        value = os.getenv(env_name, "").strip()
        if value:
            config[key] = value if key != "provider" else value[:80]
    return config


def get_config() -> dict[str, Any]:
    config = _resolve_server_config()
    if config["api_key"]:
        config["api_key"] = MASK
    config["configured"] = bool(config["api_key"] and config["model"] and config["base_url"])
    return config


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
    config = _resolve_server_config()
    request_keys = api_keys._REQUEST_KEYS.get() or {}
    for config_key, request_key in (("base_url", "AI_BASE_URL"), ("model", "AI_MODEL"), ("api_key", "AI_API_KEY")):
        if request_keys.get(request_key):
            config[config_key] = request_keys[request_key]
    return config



def _content(document: dict[str, Any]) -> str:
    value = document["choices"][0]["message"]["content"]
    if isinstance(value, list):
        return "".join(part.get("text", "") if isinstance(part, dict) else str(part) for part in value)
    return str(value)


_TOOL_MARKUP_RE = re.compile(
    r"<\|tool_call\|>.*?(?:<\|tool_call\|>|$)|<tool_call>.*?</tool_call>|call:[a-zA-Z_][\w-]*:(?:\{.*?\}|.*)$",
    re.IGNORECASE | re.DOTALL,
)


def sanitize_tool_markup(content: str | None) -> str:
    """Remove provider-specific raw tool-call markup from user-visible text."""
    if not content:
        return ""
    return _TOOL_MARKUP_RE.sub("", str(content)).strip()


def _extract_text_parts(content: Any) -> str:
    if content is None:
        return ""
    if isinstance(content, list):
        return "".join(
            str(part.get("text", "")) if isinstance(part, dict) else str(part)
            for part in content
        )
    return str(content)



def _sanitize_parsed_response(parsed: dict[str, Any]) -> dict[str, Any]:
    parsed["content"] = sanitize_tool_markup(parsed.get("content"))
    return parsed


def _merge_tool_call_delta(acc: dict[int, dict[str, Any]], delta_calls: list[Any]) -> None:
    for pos, tc in enumerate(delta_calls):
        if not isinstance(tc, dict):
            continue
        idx = tc.get("index", pos)
        if not isinstance(idx, int):
            idx = pos
        entry = acc.setdefault(
            idx,
            {"id": "", "type": "function", "function": {"name": "", "arguments": ""}},
        )
        if tc.get("id"):
            entry["id"] = str(tc["id"])
        if tc.get("type"):
            entry["type"] = str(tc["type"])
        fn = tc.get("function")
        if isinstance(fn, dict):
            if fn.get("name"):
                entry["function"]["name"] = str(fn["name"])
            if fn.get("arguments") is not None:
                args = fn["arguments"]
                if isinstance(args, dict):
                    entry["function"]["arguments"] = json.dumps(args)
                else:
                    entry["function"]["arguments"] += str(args)


def _normalize_tool_calls(raw_calls: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_calls, list):
        return []
    normalized: list[dict[str, Any]] = []
    for i, tc in enumerate(raw_calls):
        if not isinstance(tc, dict):
            continue
        fn = tc.get("function") if isinstance(tc.get("function"), dict) else {}
        name = str(fn.get("name") or "").strip()
        if not name:
            continue
        args = fn.get("arguments")
        if isinstance(args, dict):
            args_str = json.dumps(args)
        elif args is None:
            args_str = "{}"
        else:
            args_str = str(args)
        normalized.append(
            {
                "id": str(tc.get("id") or f"call_{i + 1}"),
                "type": str(tc.get("type") or "function"),
                "function": {"name": name, "arguments": args_str},
            }
        )
    return normalized


def _parse_chat_completion(raw: str) -> dict[str, Any]:
    cleaned = (raw or "").lstrip("\ufeff").strip()
    if not cleaned:
        raise ValueError("provider returned an empty response")

    # Fast path: standard single JSON object
    try:
        document = json.loads(cleaned)
        if isinstance(document, dict):
            if document.get("error") and not document.get("choices"):
                err = document["error"]
                msg = err.get("message") if isinstance(err, dict) else str(err)
                raise ValueError(f"provider error: {msg}")
            choices = document.get("choices") or []
            if choices and isinstance(choices[0], dict):
                choice = choices[0]
                message = choice.get("message") or {}
                content = _extract_text_parts(message.get("content")).strip()
                tool_calls = _normalize_tool_calls(message.get("tool_calls"))
                finish_reason = choice.get("finish_reason") or ""
                if content or tool_calls:
                    return {
                        "role": "assistant",
                        "content": content,
                        "tool_calls": tool_calls,
                        "finish_reason": finish_reason,
                    }
    except json.JSONDecodeError:
        pass

    # Multi-object / SSE / concatenated JSON fallback
    documents: list[dict[str, Any]] = []
    # Try SSE line-by-line first if "data:" frames are present
    if "data:" in cleaned:
        for line in cleaned.splitlines():
            line = line.strip()
            if not line or line.startswith(":"):
                continue
            if line.startswith("data:"):
                line = line[5:].strip()
            if line == "[DONE]":
                continue
            try:
                doc = json.loads(line)
                if isinstance(doc, dict):
                    documents.append(doc)
            except json.JSONDecodeError:
                continue

    # If no SSE documents were parsed, decode concatenated JSON objects with raw_decode
    if not documents:
        decoder = json.JSONDecoder()
        position = 0
        length = len(cleaned)
        while position < length:
            while position < length and cleaned[position].isspace():
                position += 1
            if position >= length:
                break
            try:
                doc, end = decoder.raw_decode(cleaned, position)
                if isinstance(doc, dict):
                    documents.append(doc)
                position = end
            except json.JSONDecodeError:
                next_brace = cleaned.find("{", position + 1)
                if next_brace < 0:
                    break
                position = next_brace

    texts: list[str] = []
    message_tool_calls: list[dict[str, Any]] = []
    delta_tool_calls: dict[int, dict[str, Any]] = {}
    finish_reason = ""

    for doc in documents:
        if doc.get("error") and not doc.get("choices"):
            err = doc["error"]
            msg = err.get("message") if isinstance(err, dict) else str(err)
            raise ValueError(f"provider error: {msg}")
        choices = doc.get("choices") or []
        if not choices or not isinstance(choices[0], dict):
            continue
        choice = choices[0]
        if choice.get("finish_reason"):
            finish_reason = str(choice["finish_reason"])
        message = choice.get("message")
        if isinstance(message, dict):
            text_part = _extract_text_parts(message.get("content"))
            if text_part:
                texts.append(text_part)
            if message.get("tool_calls"):
                message_tool_calls.extend(_normalize_tool_calls(message.get("tool_calls")))
        delta = choice.get("delta")
        if isinstance(delta, dict):
            text_part = _extract_text_parts(delta.get("content"))
            if text_part:
                texts.append(text_part)
            if isinstance(delta.get("tool_calls"), list):
                _merge_tool_call_delta(delta_tool_calls, delta["tool_calls"])

    combined_tool_calls = message_tool_calls or _normalize_tool_calls(
        [delta_tool_calls[idx] for idx in sorted(delta_tool_calls)]
    )
    combined_content = "".join(texts).strip()
    if combined_content or combined_tool_calls:
        return {
            "role": "assistant",
            "content": combined_content,
            "tool_calls": combined_tool_calls,
            "finish_reason": finish_reason,
        }
    raise ValueError("provider returned no readable assistant content")


def _response_text(raw: str) -> str:
    parsed = _parse_chat_completion(raw)
    content = sanitize_tool_markup(parsed.get("content"))
    if content:
        return content
    raise ValueError("provider returned no readable assistant content")


def _parse_sanitized_completion(raw: str) -> dict[str, Any]:
    return _sanitize_parsed_response(_parse_chat_completion(raw))


def _retry_plain_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        *messages,
        {
            "role": "system",
            "content": "Answer in plain English. Do not output tool-call markup; use only the provided tools when needed.",
        },
    ]


AI_COOLDOWN_NAME = "AI_API_KEY"


class _AIFallbackError(Exception):
    """Error that should rotate to the next configured AI endpoint."""


def _ai_endpoints() -> list[dict[str, str]]:
    """Ordered AI endpoints: base config, then AI_*_2 .. AI_*_5; cooling ones last.

    Each endpoint is (provider, base_url, model, api_key); numbered entries
    inherit anything they omit from the base config. BYOK request keys
    (X-AI-Api-Key) replace the server config entirely and never fall back to a
    deployment's own key.
    """
    request_keys = api_keys._REQUEST_KEYS.get() or {}
    base = _resolve_server_config()
    if request_keys.get("AI_API_KEY"):
        base_url = (request_keys.get("AI_BASE_URL") or base["base_url"]).strip().rstrip("/")
        model = (request_keys.get("AI_MODEL") or base["model"]).strip()
        if not (base_url and model):
            return []
        return [{"provider": base["provider"], "base_url": base_url, "model": model, "api_key": request_keys["AI_API_KEY"]}]

    endpoints: list[dict[str, str]] = []
    seen: set[tuple[str, str, str]] = set()

    def add(provider: str, base_url: str, model: str, api_key: str) -> None:
        api_key = (api_key or "").strip()
        base_url = (base_url or "").strip().rstrip("/") or base["base_url"].strip().rstrip("/")
        model = (model or "").strip() or base["model"].strip()
        provider = (provider or "").strip() or base["provider"]
        identity = (base_url, model, api_key)
        if not (api_key and base_url and model) or identity in seen:
            return
        seen.add(identity)
        endpoints.append({"provider": provider, "base_url": base_url, "model": model, "api_key": api_key})

    add(base["provider"], base["base_url"], base["model"], base["api_key"])
    for idx in range(2, 6):
        add(
            os.getenv(f"AI_PROVIDER_{idx}", ""),
            os.getenv(f"AI_BASE_URL_{idx}", ""),
            os.getenv(f"AI_MODEL_{idx}", ""),
            os.getenv(f"AI_API_KEY_{idx}", ""),
        )
    healthy = [ep for ep in endpoints if not api_keys.is_key_cooling(AI_COOLDOWN_NAME, ep["api_key"])]
    return healthy or endpoints


def _post_chat(endpoint: dict[str, str], body: dict[str, Any], timeout: int = 45) -> str:
    payload = json.dumps(body).encode()
    request = urllib.request.Request(
        f"{endpoint['base_url']}/chat/completions",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {endpoint['api_key']}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read().decode()
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
        except Exception:
            pass
        message = f"AI provider HTTP {exc.code}: {detail or exc.reason}"
        if exc.code in (401, 402, 403, 429) or 500 <= exc.code < 600:
            api_keys.mark_key_failed(AI_COOLDOWN_NAME, endpoint["api_key"], exc.code)
            raise _AIFallbackError(message) from exc
        raise RuntimeError(message) from exc
    except OSError as exc:  # URLError, socket timeout, connection resets
        message = f"AI provider request failed: {exc}"
        reason = getattr(exc, "reason", None)
        if isinstance(exc, TimeoutError) or isinstance(reason, TimeoutError) or "timed out" in str(exc).lower():
            api_keys.mark_key_failed(AI_COOLDOWN_NAME, endpoint["api_key"])
            raise _AIFallbackError(message) from exc
        raise RuntimeError(message) from exc


def _run_with_fallback(body: dict[str, Any], parse: Callable[[str], Any]) -> Any:
    endpoints = _ai_endpoints()
    if not endpoints:
        return None
    last_error: Exception | None = None
    for endpoint in endpoints:
        body["model"] = endpoint["model"]
        try:
            return parse(_post_chat(endpoint, body))
        except _AIFallbackError as exc:
            last_error = exc
            continue
        except (KeyError, IndexError, ValueError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"AI provider request failed: {exc}") from exc
    raise RuntimeError(str(last_error))


def chat_with_tools(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
    temperature: float = 0.3,
) -> dict[str, Any] | None:
    body: dict[str, Any] = {"model": "", "messages": messages, "temperature": temperature}
    if tools:
        body["tools"] = tools
        body["tool_choice"] = "auto"
    result = _run_with_fallback(body, _parse_sanitized_completion)
    if result and not result.get("content") and not result.get("tool_calls"):
        body["messages"] = _retry_plain_messages(messages)
        result = _run_with_fallback(body, _parse_sanitized_completion)
    return result


def chat(messages: list[dict[str, str]], temperature: float = 0.3) -> str | None:
    body: dict[str, Any] = {"model": "", "messages": messages, "temperature": temperature}
    try:
        return _run_with_fallback(body, _response_text)
    except RuntimeError as exc:
        if "no readable assistant content" not in str(exc):
            raise
        body["messages"] = _retry_plain_messages(messages)
        return _run_with_fallback(body, _response_text)


def status() -> str:
    return "configured" if get_config()["configured"] else "demo"
