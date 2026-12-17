from __future__ import annotations

import logging
from typing import Any

from fastapi.testclient import TestClient
from tavily import InvalidAPIKeyError, UsageLimitExceededError
from tavily.errors import TimeoutError as TavilyTimeoutError

from backend.main import app
from backend.search_service import SearchProviderError, TavilySearchService, search_service
from backend.search_tools import (
    TOOL_SCHEMAS,
    search_competitors,
    search_industry_trends,
    search_market_research,
    search_news,
)


def _reset_service(svc: TavilySearchService) -> None:
    svc._client = None
    svc._client_key = ""
    svc.clear_cache()


def test_search_health_never_exposes_key(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-super-secret-key-999")
    _reset_service(search_service)

    with TestClient(app) as client:
        res = client.get("/search/health")
        health = client.get("/health")

    assert res.status_code == 200
    assert res.json() == {"provider": "tavily", "configured": True}
    assert "tvly-super-secret-key-999" not in res.text
    assert health.status_code == 200
    assert health.json()["search_provider"] == "tavily"
    assert health.json()["search"] == "configured"
    assert "tvly-super-secret-key-999" not in health.text


def test_missing_tavily_key_returns_503(monkeypatch, tmp_path):
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    monkeypatch.setattr("backend.search_service.Path", lambda *a, **kw: tmp_path / "missing.env")
    _reset_service(search_service)

    with TestClient(app) as client:
        res = client.post("/search/test", json={"q": "bakery trends"})

    assert res.status_code == 503
    assert res.json()["detail"]["code"] == "search_not_configured"


def test_tavily_search_web_news_extract_and_cache(monkeypatch, caplog):
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-secret-token-123")
    calls: list[tuple[str, dict[str, Any]]] = []

    class FakeClient:
        def search(self, **kwargs):
            calls.append(("search", kwargs))
            return {
                "results": [
                    {
                        "title": "Hyderabad Boutique Trends",
                        "url": "https://example.com/hyd-boutique",
                        "content": "Aari and maggam work reels drive high engagement.",
                        "score": 0.91234,
                        "published_date": "2026-12-10",
                    }
                ]
            }

        def extract(self, **kwargs):
            calls.append(("extract", kwargs))
            return {
                "results": [
                    {
                        "url": "https://example.com/hyd-boutique",
                        "title": "Hyderabad Boutique Trends",
                        "raw_content": "Full extracted article body.",
                    }
                ]
            }

    svc = TavilySearchService()
    svc._client = FakeClient()
    svc._client_key = "tvly-secret-token-123"

    with caplog.at_level(logging.INFO, logger="marketmind.search"):
        web_res = svc.search_web("aari embroidery", max_results=5)
        cached_res = svc.search_web("aari embroidery", max_results=5)
        news_res = svc.search_news("bridal fashion", days=7)
        ext_res = svc.extract_page(["https://example.com/hyd-boutique"])

    assert web_res["provider"] == "tavily"
    assert web_res["cached"] is False
    assert cached_res["cached"] is True
    assert len(calls) == 3  # 1 web (second cached), 1 news, 1 extract
    assert calls[0][1]["search_depth"] == "basic"
    assert calls[0][1]["max_results"] == 5
    assert calls[1][1]["topic"] == "news"

    item = web_res["results"][0]
    assert item == {
        "title": "Hyderabad Boutique Trends",
        "url": "https://example.com/hyd-boutique",
        "content": "Aari and maggam work reels drive high engagement.",
        "score": 0.9123,
        "published_date": "2026-12-10",
    }
    assert news_res["topic"] == "news"
    assert ext_res["results"][0]["content"] == "Full extracted article body."
    assert "tvly-secret-token-123" not in caplog.text


def test_tavily_empty_results(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-ok")

    class EmptyClient:
        def search(self, **kwargs):
            return {"results": []}

    svc = TavilySearchService()
    svc._client = EmptyClient()
    res = svc.search_web("obscure query")
    assert res["results"] == []


def test_tavily_errors_and_credit_exhaustion(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-secret-leak-check")

    class ErrorClient:
        def __init__(self, exc: Exception) -> None:
            self.exc = exc

        def search(self, **kwargs):
            raise self.exc

    for exc, expected_code, expected_status in [
        (UsageLimitExceededError("Usage limit exceeded"), "search_credits_exhausted", 402),
        (InvalidAPIKeyError("Invalid key tvly-secret-leak-check"), "search_auth_error", 401),
        (TavilyTimeoutError(20.0), "search_timeout", 504),
        (RuntimeError("HTTP 429 rate limit exceeded"), "search_rate_limit", 429),
    ]:
        svc = TavilySearchService()
        svc._client = ErrorClient(exc)
        svc._client_key = "tvly-secret-leak-check"
        try:
            svc.search_web("test query")
            raise AssertionError(f"Expected SearchProviderError for {exc}")
        except SearchProviderError as err:
            assert err.code == expected_code
            assert err.status_code == expected_status
            assert "tvly-secret-leak-check" not in str(err)


def test_agent_tools_and_assistant_surface_sources(monkeypatch):
    import asyncio
    from backend import assistant

    monkeypatch.setenv("TAVILY_API_KEY", "tvly-test")
    _reset_service(search_service)

    class FakeClient:
        def search(self, **kwargs):
            return {
                "results": [
                    {
                        "title": "Top Custom Cake Shops in Hyderabad",
                        "url": "https://example.com/cakes-hyd",
                        "content": "Custom birthday cake pricing and reel ideas.",
                        "score": 0.88,
                        "published_date": "2026-12-01",
                    }
                ]
            }

    search_service._client = FakeClient()
    search_service._client_key = "tvly-test"

    ctx = {
        "profile": {"name": "Sweet Corner", "category": "Bakery", "location": "Hyderabad"},
        "product": {"name": "Birthday Cakes", "category": "Custom Cakes", "target_geography": "Hyderabad"},
    }

    comp = asyncio.run(search_competitors("custom cakes", context=ctx))
    mr = asyncio.run(search_market_research("pricing benchmarks", context=ctx))
    tr = asyncio.run(search_industry_trends("cake decoration", context=ctx))
    nw = asyncio.run(search_news("bakery demand", context=ctx))

    assert [s["function"]["name"] for s in TOOL_SCHEMAS] == [
        "search_competitors",
        "search_market_research",
        "search_industry_trends",
        "search_news",
    ]
    assert "Birthday Cakes" in comp["query"]
    assert "Hyderabad" in comp["query"]
    assert mr["results"][0]["url"] == "https://example.com/cakes-hyd"
    assert "does not fabricate Google Trends" in tr["metric_note"]
    assert nw["tool"] == "search_news"

    turn = {"n": 0}

    def fake_chat_with_tools(messages, tools=None):
        turn["n"] += 1
        if turn["n"] == 1:
            return {
                "content": "",
                "tool_calls": [
                    {
                        "id": "call_1",
                        "function": {
                            "name": "search_competitors",
                            "arguments": '{"query": "custom birthday cakes"}',
                        },
                    }
                ],
            }
        return {"content": "Found competitor benchmarks from https://example.com/cakes-hyd.", "tool_calls": []}

    monkeypatch.setattr(assistant, "ai_chat_with_tools", fake_chat_with_tools)

    with TestClient(app) as client:
        res = client.post(
            "/assistant",
            json={"business_id": 1, "message": "Find local competitors for Birthday Cakes"},
        )
        trends_res = client.post("/trends/live", json={"business_id": 1, "range_days": 30})

    assert res.status_code == 200
    body = res.json()
    assert body["research_results"][0]["tool"] == "search_competitors"
    assert body["research_results"][0]["results"][0]["url"] == "https://example.com/cakes-hyd"
    assert trends_res.status_code == 200
    assert trends_res.json()["provider"] == "tavily"
    assert trends_res.json()["timeline"] == []
