from __future__ import annotations

import logging
import os
import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from tavily import (
    BadRequestError,
    InvalidAPIKeyError,
    MissingAPIKeyError,
    TavilyClient,
    UsageLimitExceededError,
)
from tavily.errors import ForbiddenError, TimeoutError as TavilyTimeoutError

from . import api_keys

logger = logging.getLogger("marketmind.search")

CACHE_TTL_SECONDS = 600
DEFAULT_MAX_RESULTS = 5


class SearchProviderError(RuntimeError):
    def __init__(self, message: str, status_code: int = 502, code: str = "search_error") -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code


class SearchProvider(ABC):
    @abstractmethod
    def is_configured(self) -> bool: ...

    @abstractmethod
    def search_web(
        self,
        query: str,
        max_results: int = DEFAULT_MAX_RESULTS,
        search_depth: str = "basic",
    ) -> dict[str, Any]: ...

    @abstractmethod
    def search_news(
        self,
        query: str,
        max_results: int = DEFAULT_MAX_RESULTS,
        days: int = 7,
    ) -> dict[str, Any]: ...

    @abstractmethod
    def extract_page(self, urls: list[str] | str) -> dict[str, Any]: ...


def _read_api_key() -> str:
    key = api_keys.get_credential("TAVILY_API_KEY").strip()
    if key:
        return key
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() == "TAVILY_API_KEY":
                return v.strip().strip('"').strip("'")
    return ""


def _redact(text: str, secret: str) -> str:
    if secret and secret in text:
        return text.replace(secret, "[REDACTED]")
    return text


def _normalize_results(raw_results: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for item in raw_results or []:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "").strip()
        title = str(item.get("title") or url or "Untitled source").strip()
        content = str(item.get("content") or "").strip()
        score = item.get("score")
        published_date = item.get("published_date")
        entry: dict[str, Any] = {
            "title": title,
            "url": url,
            "content": content,
            "score": round(float(score), 4) if isinstance(score, (int, float)) else None,
            "published_date": str(published_date).strip() if published_date else None,
        }
        normalized.append(entry)
    return normalized


class TavilySearchService(SearchProvider):
    def __init__(self, ttl_seconds: int = CACHE_TTL_SECONDS) -> None:
        self.ttl_seconds = ttl_seconds
        self._client: Any = None
        self._client_key: str = ""
        self._cache: dict[tuple[Any, ...], tuple[float, dict[str, Any]]] = {}

    def clear_cache(self) -> None:
        self._cache.clear()

    def reload_config(self) -> None:
        """Reset client if API key changed."""
        new_key = _read_api_key()
        if new_key != self._client_key:
            self._client = None
            self._client_key = ""

    def is_configured(self) -> bool:
        return bool(api_keys.get_credential_pool("TAVILY_API_KEY"))

    def _client_for(self, key: str) -> Any:
        """Client for one key. Request-scoped BYOK keys never replace the shared client."""
        if api_keys.get_request_key("TAVILY_API_KEY"):
            return TavilyClient(api_key=key)
        # An injected _client (tests) has no key recorded; keep using it as-is.
        if self._client is not None and (self._client_key == key or not self._client_key):
            return self._client
        self._client_key = key
        self._client = TavilyClient(api_key=key)
        return self._client

    def _get_client(self) -> Any:
        keys = api_keys.get_credential_pool("TAVILY_API_KEY")
        if not keys:
            raise SearchProviderError(
                "TAVILY_API_KEY is not configured in the backend environment.",
                status_code=503,
                code="search_not_configured",
            )
        return self._client_for(keys[0])

    def _run_with_fallback(self, fn: Any) -> Any:
        """Run fn(client) over the key pool, cooling down rejected/quota-hit keys."""
        keys = api_keys.get_credential_pool("TAVILY_API_KEY")
        if not keys:
            raise SearchProviderError(
                "TAVILY_API_KEY is not configured in the backend environment.",
                status_code=503,
                code="search_not_configured",
            )
        last_err: SearchProviderError | None = None
        for key in keys:
            try:
                return fn(self._client_for(key))
            except Exception as exc:
                err = self._classify_error(exc)
                if err.status_code in (401, 402, 403, 429, 502, 504):
                    api_keys.mark_key_failed("TAVILY_API_KEY", key, err.status_code)
                    last_err = err
                    continue
                raise err from exc
        raise last_err or SearchProviderError("All Tavily API keys failed.", 502, "search_upstream_error")

    def _cache_get(self, cache_key: tuple[Any, ...]) -> dict[str, Any] | None:
        if api_keys.get_request_key("TAVILY_API_KEY"):
            return None
        entry = self._cache.get(cache_key)
        if not entry:
            return None
        ts, payload = entry
        if time.monotonic() - ts > self.ttl_seconds:
            self._cache.pop(cache_key, None)
            return None
        return {**payload, "cached": True}

    def _cache_set(self, cache_key: tuple[Any, ...], payload: dict[str, Any]) -> None:
        # The cache is shared across callers, so a BYOK result must not seed it.
        if api_keys.get_request_key("TAVILY_API_KEY"):
            return
        self._cache[cache_key] = (time.monotonic(), payload)

    def _classify_error(self, exc: Exception) -> SearchProviderError:
        if isinstance(exc, SearchProviderError):
            return exc
        msg = str(exc) or exc.__class__.__name__
        for secret in (self._client_key, _read_api_key(), *api_keys.get_credential_pool("TAVILY_API_KEY")):
            msg = _redact(msg, secret)
        if isinstance(exc, MissingAPIKeyError):
            return SearchProviderError("TAVILY_API_KEY is not configured.", 503, "search_not_configured")
        if isinstance(exc, InvalidAPIKeyError):
            return SearchProviderError("Tavily API key was rejected.", 401, "search_auth_error")
        if isinstance(exc, UsageLimitExceededError):
            return SearchProviderError("Tavily usage limit or credits exhausted.", 402, "search_credits_exhausted")
        if isinstance(exc, ForbiddenError):
            return SearchProviderError("Tavily access forbidden or plan limit reached.", 403, "search_forbidden")
        if isinstance(exc, (TavilyTimeoutError, TimeoutError)):
            return SearchProviderError("Tavily search timed out.", 504, "search_timeout")
        if isinstance(exc, BadRequestError):
            return SearchProviderError(f"Invalid Tavily search request: {msg}", 400, "invalid_arguments")

        lower = msg.lower()
        if "429" in lower or "rate limit" in lower or "too many requests" in lower:
            return SearchProviderError("Tavily rate limit reached. Try again shortly.", 429, "search_rate_limit")
        if "credit" in lower or "quota" in lower or "usage limit" in lower:
            return SearchProviderError("Tavily usage limit or credits exhausted.", 402, "search_credits_exhausted")
        if "timeout" in lower or "timed out" in lower:
            return SearchProviderError("Tavily search timed out.", 504, "search_timeout")
        if "401" in lower or "unauthorized" in lower or "invalid api key" in lower:
            return SearchProviderError("Tavily API key was rejected.", 401, "search_auth_error")
        return SearchProviderError(f"Tavily search failed: {msg}", 502, "search_upstream_error")

    def search_web(
        self,
        query: str,
        max_results: int = DEFAULT_MAX_RESULTS,
        search_depth: str = "basic",
        topic: str = "general",
        days: int | None = None,
        time_range: str | None = None,
    ) -> dict[str, Any]:
        clean_query = (query or "").strip()
        if not clean_query:
            raise SearchProviderError("Search query cannot be empty.", 400, "invalid_arguments")

        depth = search_depth if search_depth in {"basic", "advanced"} else "basic"
        limit = max(1, min(int(max_results or DEFAULT_MAX_RESULTS), 5))
        cache_key = ("web", clean_query.lower(), limit, depth, topic, days, time_range)
        cached = self._cache_get(cache_key)
        if cached is not None:
            return cached

        kwargs: dict[str, Any] = {
            "query": clean_query,
            "search_depth": depth,
            "topic": topic,
            "max_results": limit,
            "timeout": 20.0,
        }
        if days is not None:
            kwargs["days"] = int(days)
        if time_range:
            kwargs["time_range"] = time_range

        try:
            logger.info("Tavily search topic=%s depth=%s max_results=%s", topic, depth, limit)
            raw = self._run_with_fallback(lambda client: client.search(**kwargs))
        except Exception as exc:
            err = self._classify_error(exc)
            logger.warning("Tavily search error code=%s status=%s", err.code, err.status_code)
            raise err from exc

        results = _normalize_results(raw.get("results") if isinstance(raw, dict) else [])
        payload = {
            "provider": "tavily",
            "query": clean_query,
            "topic": topic,
            "search_depth": depth,
            "results": results,
            "cached": False,
        }
        self._cache_set(cache_key, payload)
        return payload

    def search_news(
        self,
        query: str,
        max_results: int = DEFAULT_MAX_RESULTS,
        days: int = 7,
        search_depth: str = "basic",
    ) -> dict[str, Any]:
        return self.search_web(
            query=query,
            max_results=max_results,
            search_depth=search_depth,
            topic="news",
            days=max(1, min(int(days or 7), 30)),
        )

    def extract_page(self, urls: list[str] | str, extract_depth: str = "basic") -> dict[str, Any]:
        url_list = [u.strip() for u in ([urls] if isinstance(urls, str) else urls) if str(u).strip()]
        if not url_list:
            raise SearchProviderError("extract_page requires at least one URL.", 400, "invalid_arguments")

        depth = extract_depth if extract_depth in {"basic", "advanced"} else "basic"
        cache_key = ("extract", tuple(url_list), depth)
        cached = self._cache_get(cache_key)
        if cached is not None:
            return cached

        try:
            logger.info("Tavily extract count=%s depth=%s", len(url_list), depth)
            raw = self._run_with_fallback(
                lambda client: client.extract(urls=url_list, extract_depth=depth, timeout=20.0)
            )
        except Exception as exc:
            err = self._classify_error(exc)
            logger.warning("Tavily extract error code=%s status=%s", err.code, err.status_code)
            raise err from exc

        items = []
        for entry in (raw.get("results") if isinstance(raw, dict) else []) or []:
            if not isinstance(entry, dict):
                continue
            items.append(
                {
                    "url": str(entry.get("url") or "").strip(),
                    "title": str(entry.get("title") or entry.get("url") or "").strip(),
                    "content": str(entry.get("raw_content") or entry.get("content") or "").strip(),
                }
            )
        payload = {
            "provider": "tavily",
            "urls": url_list,
            "results": items,
            "cached": False,
        }
        self._cache_set(cache_key, payload)
        return payload


search_service = TavilySearchService()