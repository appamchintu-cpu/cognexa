"""Provider key-pool rotation: YouTube connector and Google Trends SerpApi→SearchApi fallback."""
from __future__ import annotations

import asyncio

import httpx
import pytest

from backend import api_keys, trend_intelligence
from backend.connectors import youtube
from backend.trend_intelligence import SearchProviderError


def test_youtube_connector_rotates_to_backup_key(monkeypatch):
    monkeypatch.setenv("YOUTUBE_API_KEY", "yt-bad")
    monkeypatch.setenv("YOUTUBE_API_KEY_2", "yt-good")
    monkeypatch.setattr(api_keys, "_KEY_COOLDOWNS", {})
    keys_tried: list[str] = []

    class _Resp:
        def __init__(self, status: int, payload: dict):
            self.status = status
            self.payload = payload

        def raise_for_status(self) -> None:
            if self.status >= 400:
                raise httpx.HTTPStatusError(
                    f"HTTP {self.status}",
                    request=httpx.Request("GET", "https://www.googleapis.com/youtube/v3/channels"),
                    response=httpx.Response(self.status),
                )

        def json(self) -> dict:
            return self.payload

    channel = {
        "items": [
            {
                "id": "UC1",
                "contentDetails": {"relatedPlaylists": {"uploads": "UU1"}},
                "statistics": {"subscriberCount": "5", "viewCount": "9"},
                "snippet": {"title": "Bakery"},
            }
        ]
    }

    class _Client:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def get(self, url, params=None):
            keys_tried.append(params["key"])
            if params["key"] == "yt-bad":
                return _Resp(429, {})
            return _Resp(200, channel)

    monkeypatch.setattr(youtube.httpx, "AsyncClient", _Client)
    data = asyncio.run(youtube.fetch_channel_data("@bakery"))
    assert data["channel_id"] == "UC1"
    assert keys_tried == ["yt-bad", "yt-good"]
    assert api_keys.is_key_cooling("YOUTUBE_API_KEY", "yt-bad")


def test_trends_single_topic_falls_back_from_serpapi_to_searchapi(monkeypatch, tmp_path):
    monkeypatch.setenv("COGNEXA_DB", str(tmp_path / "trends.db"))
    monkeypatch.setenv("SERPAPI_API_KEY", "serp-dead")
    monkeypatch.setenv("SEARCHAPI_API_KEY", "sa-key")
    monkeypatch.setattr(api_keys, "_KEY_COOLDOWNS", {})

    def dead_serpapi(params, key):
        raise SearchProviderError("quota exhausted", status_code=429, code="quota_exhausted")

    searchapi_calls: list[tuple[list[str], str]] = []

    def fake_searchapi(topics, geo, range_days):
        searchapi_calls.append((list(topics), geo))
        return {
            "timeline": [{"topic": topics[0], "date": "2026-01-04", "value": 42.0}],
            "related": [{"topic": "guava", "index_value": 80, "classification": "rising"}],
        }

    monkeypatch.setattr(trend_intelligence.serpapi_provider, "_call", dead_serpapi)
    monkeypatch.setattr(trend_intelligence.searchapi_provider, "fetch_trends", fake_searchapi)

    result = asyncio.run(
        trend_intelligence.get_single_topic_timeseries(
            user_id="u1",
            business_id=1,
            product_id=None,
            topic="bakery",
            range_days=30,
            granularity="weekly",
            geo="IN",
            geo_scope="India-level (IN)",
        )
    )
    assert searchapi_calls == [(["bakery"], "IN")]
    assert result["cached"] is False
    assert api_keys.is_key_cooling("SERPAPI_API_KEY", "serp-dead")


def test_searchapi_payload_normalizes_to_serpapi_shape(monkeypatch):
    monkeypatch.setattr(
        trend_intelligence.searchapi_provider,
        "fetch_trends",
        lambda topics, geo, range_days: {
            "timeline": [
                {"topic": "bakery", "date": "2026-01-04", "value": 42.0},
                {"topic": "bread", "date": "2026-01-04", "value": 17.5},
            ],
            "related": [{"topic": "sourdough", "index_value": 80, "classification": "stable"}],
        },
    )
    adapted = trend_intelligence._trends_from_searchapi(["bakery", "bread"], "IN", 30, "India-level (IN)")
    assert [(pt["topic"], pt["value"], pt["source"]) for pt in adapted["timeline"]] == [
        ("bakery", 42.0, "searchapi"),
        ("bread", 17.5, "searchapi"),
    ]
    assert adapted["related_queries"] == [
        {
            "topic": "sourdough",
            "value": 80,
            "extracted_value": 80,
            "classification": "top",
            "rank": 1,
            "geography": "India-level (IN)",
            "source": "searchapi_related_queries",
        }
    ]


def test_hindsight_rows_purged_when_server_key_not_allowed(monkeypatch, tmp_path):
    monkeypatch.setenv("COGNEXA_DB", str(tmp_path / "keys.db"))
    monkeypatch.delenv("HINDSIGHT_ALLOW_SERVER_KEY", raising=False)
    api_keys.ensure_table()
    with api_keys._connect() as db:
        db.execute(
            "INSERT INTO api_credentials (key_name, value, updated_at) VALUES (?, ?, ?)",
            ("HINDSIGHT_API_KEY", "stale-server-key", "2026-01-01"),
        )
    api_keys.ensure_table()
    with api_keys._connect() as db:
        rows = db.execute("SELECT key_name FROM api_credentials WHERE key_name LIKE 'HINDSIGHT_%'").fetchall()
    assert rows == []
