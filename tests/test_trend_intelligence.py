from __future__ import annotations

import json
import sqlite3
import shutil
from pathlib import Path

from fastapi.testclient import TestClient

from backend import db, main, memory, search_service, trend_intelligence


def test_normalize_date_extracts_year_from_range_labels() -> None:
    assert trend_intelligence.SerpApiGoogleTrendsProvider._normalize_date({"date": "Aug 2–8, 2026"}) == "2026-08-02"
    assert trend_intelligence.SerpApiGoogleTrendsProvider._normalize_date({"date": "Dec 21–27, 2025"}) == "2025-12-21"
    assert trend_intelligence.SerpApiGoogleTrendsProvider._normalize_date({"date": "Dec 20 – 26, 2026"}) == "2026-12-20"
    assert trend_intelligence.SerpApiGoogleTrendsProvider._normalize_date({"date": "Nov 29 – Dec 5, 2026"}) == "2026-11-29"
    assert trend_intelligence.SerpApiGoogleTrendsProvider._normalize_date({"date": "Dec 27, 2026 – Jan 2, 2027"}) == "2026-12-27"


def _setup_temp_db(monkeypatch, tmp_path: Path) -> Path:
    src = Path("backend/marketmind.db")
    dst = tmp_path / "marketmind_ti.db"
    shutil.copyfile(src, dst)
    monkeypatch.setenv("MARKETMIND_DB", str(dst))
    client = TestClient(main.app)
    client.post("/reset-demo")
    return dst


def test_saved_business_context_and_isolation(monkeypatch, tmp_path: Path) -> None:
    _setup_temp_db(monkeypatch, tmp_path)
    monkeypatch.setenv("MARKETMIND_API_TOKENS", "tok-alice:alice,tok-bob:bob")

    with db.connect() as conn:
        cur = conn.execute(
            "INSERT INTO businesses (name, category, location, audience, products, price_range, goal, brand_tone) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("Biz Two", "Fashion", "Mumbai", "Brides", "Lehengas", "High", "Orders", "Elegant"),
        )
        biz2_id = cur.lastrowid
        biz2_prod_id = conn.execute("INSERT INTO products (business_id, name) VALUES (?, ?)", (biz2_id, "Bridal Lehengas")).lastrowid

    ctx = trend_intelligence.load_business_context(1, 1)
    assert ctx["business_name"]
    assert ctx["product_name"] == "Birthday Cakes"

    client = TestClient(main.app)
    assert client.post("/trends/discover", json={"business_id": 1, "product_id": 1}).status_code == 401
    assert client.post("/trends/intelligence", headers={"Authorization": "Bearer tok-alice"}, json={"business_id": 1, "product_id": biz2_prod_id}).status_code == 403


def test_google_trends_provider_unavailable_and_missing_credentials(monkeypatch, tmp_path: Path) -> None:
    _setup_temp_db(monkeypatch, tmp_path)
    monkeypatch.setenv("GOOGLE_TRENDS_API_KEY", "")
    monkeypatch.setenv("YOUTUBE_API_KEY", "")
    monkeypatch.setenv("TAVILY_API_KEY", "")
    monkeypatch.setenv("SEARCHAPI_API_KEY", "")
    monkeypatch.setattr(trend_intelligence.tavily_provider, "is_configured", lambda: False)
    monkeypatch.setattr(trend_intelligence, "_read_env", lambda name: "")

    statuses = {s["provider"]: s for s in trend_intelligence.get_provider_statuses()}
    assert statuses["google_trends"]["available"] is False
    assert statuses["google_trends"]["status"] == "unavailable"
    assert statuses["youtube"]["available"] is False
    assert statuses["tavily"]["available"] is False
    assert statuses["searchapi"]["available"] is False

    client = TestClient(main.app)
    res = client.get("/trends/providers")
    assert res.status_code == 200
    assert len(res.json()["providers"]) == 5
    assert res.json()["providers"][0]["provider"] == "serpapi"


def test_topic_discovery_and_normalization_and_partial_failure(monkeypatch, tmp_path: Path) -> None:
    _setup_temp_db(monkeypatch, tmp_path)
    monkeypatch.setattr(
        trend_intelligence,
        "ai_chat",
        lambda messages, temperature=0.3: (
            json.dumps({"subtopics": ["Aari work embroidery", "Bridal blouse embroidery"]})
            if "subtopics" in messages[0]["content"]
            else json.dumps(
                {
                    "summary": "Evidence-grounded embroidery summary.",
                    "sections": {
                        "important_emerging_topics": [
                            {"point": "Aari work embroidery interest", "evidence_refs": ["Aari Blouse Guide"]}
                        ]
                    },
                    "recommendations": [
                        {
                            "title": "Showcase Aari work reels",
                            "action": "Post close-up Aari stitching process",
                            "why_for_this_business": "Fits local boutique audience",
                            "evidence_refs": ["Aari Blouse Guide"],
                        }
                    ],
                }
            )
        ),
    )
    monkeypatch.setattr(memory.memory, "retain_for_scope", lambda *a, **kw: {"stored": True})

    # Enable Tavily, YouTube, SearchApi via env and mock their network calls
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-test-key")
    monkeypatch.setenv("YOUTUBE_API_KEY", "yt-test-key")
    monkeypatch.setenv("SEARCHAPI_API_KEY", "sa-test-key")
    monkeypatch.setenv("SERPAPI_API_KEY", "serp-test-key")

    monkeypatch.setattr(
        trend_intelligence.tavily_trend_provider,
        "research",
        lambda seed, ctx, days: {
            "articles": [{"title": "Aari Blouse Guide", "url": "https://example.com/aari", "published_date": "2026-12-01", "summary": "Aari trends", "score": 0.88, "category": "industry_article"}],
            "news": [],
        },
    )

    monkeypatch.setattr(
        trend_intelligence.serpapi_provider,
        "fetch_trends",
        lambda *args, **kwargs: (_ for _ in ()).throw(search_service.SearchProviderError("HTTP 429: Too Many Requests", status_code=429, code="quota_exhausted")),
    )
    monkeypatch.setattr(
        trend_intelligence.searchapi_provider,
        "fetch_trends",
        lambda *args, **kwargs: (_ for _ in ()).throw(search_service.SearchProviderError("HTTP 429: Too Many Requests", status_code=429, code="quota_exhausted")),
    )

    # YouTube provider: mock _http_get_json to return search.list + videos.list
    def mock_http(url: str, **kw):
        if "youtube/v3/search" in url:
            return {"items": [{"id": {"videoId": "vid123"}}]}
        if "youtube/v3/videos" in url:
            return {
                "items": [
                    {
                        "id": "vid123",
                        "snippet": {"title": "Bridal Aari Work", "channelTitle": "Craft Studio", "publishedAt": "2026-12-01T00:00:00Z", "thumbnails": {"medium": {"url": "https://img/1.jpg"}}},
                        "statistics": {"viewCount": "15400", "likeCount": "600", "commentCount": "45"},
                    }
                ]
            }
        raise search_service.SearchProviderError("HTTP 429: Too Many Requests", status_code=429, code="quota_exhausted")

    monkeypatch.setattr(trend_intelligence, "_http_get_json", mock_http)

    client = TestClient(main.app)
    res = client.post(
        "/trends/intelligence",
        json={"business_id": 1, "product_id": 1, "seed_topic": "Embroidery", "granularity": "weekly", "range_days": 30},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["seed_topic"] == "Embroidery"
    assert "Aari work embroidery" in body["subtopics"]
    assert body["youtube"]["most_viewed"][0]["video_id"] == "vid123"
    assert body["youtube"]["most_viewed"][0]["view_count"] == 15400
    assert body["tavily"]["articles"][0]["title"] == "Aari Blouse Guide"
    # SerpApi failed with 429, yet partial results succeeded
    assert "serpapi" in body["provider_errors"]
    assert body["ai_insights"]["is_ai_generated"] is True
    assert body["ai_insights"]["recommendations"][0]["evidence_refs"] == ["Aari Blouse Guide"]


def test_historical_observations_dedupe_and_cache_isolation(monkeypatch, tmp_path: Path) -> None:
    _setup_temp_db(monkeypatch, tmp_path)
    monkeypatch.setenv("MARKETMIND_API_TOKENS", "tok-alice:alice,tok-bob:bob")
    monkeypatch.setattr(trend_intelligence, "ai_chat", lambda *a, **kw: None)
    monkeypatch.setattr(memory.memory, "retain_for_scope", lambda *a, **kw: None)

    obs = [
        {"related_topic": "Embroidery", "provider": "searchapi", "metric_type": "relative_interest_index", "metric_value": 55.0, "period_start": "2026-12-01", "period_end": "2026-12-07"},
        {"related_topic": "Embroidery", "provider": "searchapi", "metric_type": "relative_interest_index", "metric_value": 72.0, "period_start": "2026-12-08", "period_end": "2026-12-14"},
    ]
    n1 = trend_intelligence._store_observations("alice", 1, 1, "Embroidery", obs, "weekly", "Hyderabad")
    n2 = trend_intelligence._store_observations("alice", 1, 1, "Embroidery", obs, "weekly", "Hyderabad")
    assert n1 == 2
    assert n2 == 0  # duplicate period/scope must not overwrite or duplicate

    client = TestClient(main.app)
    alice_hist = client.get("/trends/history", params={"business_id": 1, "product_id": 1, "seed_topic": "Embroidery"}, headers={"Authorization": "Bearer tok-alice"}).json()["items"]
    bob_hist = client.get("/trends/history", params={"business_id": 1, "product_id": 1, "seed_topic": "Embroidery"}, headers={"Authorization": "Bearer tok-bob"}).json()["items"]
    assert len(alice_hist) == 2
    assert len(bob_hist) == 0

    # Cache keys are strictly scoped by user_id, business_id, product_id
    k_a_p1 = trend_intelligence._cache_key("alice", 1, 1, "tavily", {"seed": "embroidery"})
    k_b_p1 = trend_intelligence._cache_key("bob", 1, 1, "tavily", {"seed": "embroidery"})
    k_a_p2 = trend_intelligence._cache_key("alice", 1, 2, "tavily", {"seed": "embroidery"})
    assert len({k_a_p1, k_b_p1, k_a_p2}) == 3


def test_restore_legacy_observations_is_scoped_and_idempotent(monkeypatch, tmp_path: Path) -> None:
    db_path = _setup_temp_db(monkeypatch, tmp_path)
    trend_intelligence.ensure_tables()
    with sqlite3.connect(db_path) as conn:
        conn.execute("DELETE FROM trend_intel_observations")
    observations = [
        {"related_topic": "Birthday Cakes", "provider": "serpapi", "metric_type": "relative_interest_index", "metric_value": 55.0, "period_start": "2026-12-01", "period_end": "2026-12-07"},
        {"related_topic": "Birthday Cakes", "provider": "serpapi", "metric_type": "relative_interest_index", "metric_value": 72.0, "period_start": "2026-12-08", "period_end": "2026-12-14"},
    ]
    assert trend_intelligence._store_observations("default", 1, 1, "Birthday Cakes", observations, "weekly", "India") == 2

    client = TestClient(main.app)
    alice_headers = {"X-User-Id": "alice"}
    restored = client.post(
        "/trends/restore-legacy",
        headers=alice_headers,
        json={"business_id": 1, "product_id": 1, "seed_topic": "Birthday Cakes"},
    )
    assert restored.status_code == 200
    assert restored.json()["observations_copied"] == 2
    alice_history = client.get(
        "/trends/history",
        params={"business_id": 1, "product_id": 1, "seed_topic": "Birthday Cakes"},
        headers=alice_headers,
    )
    bob_history = client.get(
        "/trends/history",
        params={"business_id": 1, "product_id": 1, "seed_topic": "Birthday Cakes"},
        headers={"X-User-Id": "bob"},
    )
    assert len(alice_history.json()["items"]) == 2
    assert bob_history.json()["items"] == []

    repeated = client.post(
        "/trends/restore-legacy",
        headers=alice_headers,
        json={"business_id": 1, "product_id": 1, "seed_topic": "Birthday Cakes"},
    )
    assert repeated.json()["observations_copied"] == 0


def test_serpapi_request_and_response_normalization(monkeypatch) -> None:
    provider = trend_intelligence.SerpApiGoogleTrendsProvider()
    params = provider.build_params("Embroidery,Bridal blouses", "TIMESERIES", "IN", "today 3-m", "en", "secret")
    assert params == {
        "engine": "google_trends",
        "q": "Embroidery,Bridal blouses",
        "data_type": "TIMESERIES",
        "date": "today 3-m",
        "hl": "en",
        "api_key": "secret",
        "geo": "IN",
    }
    timeline = provider.normalize_timeseries(
        {"interest_over_time": {"timeline_data": [{"date": "Dec 1, 2026", "values": [{"query": "Embroidery", "extracted_value": 72}]}]}},
        "Embroidery",
        "India-level (IN)",
    )
    assert timeline == [{"topic": "Embroidery", "date": "2026-12-01", "raw_date_label": "Dec 1, 2026", "value": 72.0, "geography": "India-level (IN)", "source": "serpapi"}]
    queries = provider.normalize_related_queries({"related_queries": {"rising": [{"query": "aari work", "value": "+250%", "extracted_value": 250}], "top": [{"query": "embroidery designs", "value": 100}]}}, "India-level (IN)")
    assert queries[0]["classification"] == "rising"
    assert queries[0]["extracted_value"] == 250
    topics = provider.normalize_related_topics({"related_topics": {"top": [{"topic": {"title": "Bridal blouse", "type": "Topic"}, "value": 88}]}}, "India-level (IN)")
    assert topics[0]["topic"] == "Bridal blouse"
    regions = provider.normalize_geo_map({"interest_by_region": [{"location": "Telangana", "geo": "IN-TG", "extracted_value": 64}]}, "India-level (IN)")
    assert regions[0]["location"] == "Telangana"
    assert regions[0]["value"] == 64.0


def test_serpapi_missing_key_and_date_geo_helpers(monkeypatch) -> None:
    monkeypatch.setattr(trend_intelligence, "_read_env", lambda name: "")
    monkeypatch.setattr(trend_intelligence, "_key_pool", lambda name: [])
    provider = trend_intelligence.SerpApiGoogleTrendsProvider()
    status = provider.status()
    assert status["available"] is False
    assert provider.date_param(30) == "today 1-m"
    assert provider.date_param(90) == "today 3-m"
    assert provider.date_param(365) == "today 12-m"
    assert provider.date_param(1000) == "today 5-y"
    assert provider.resolve_geo_context({"target_market": "Hyderabad", "business_locality": "Kothapet"})["geography_scope"] == "India-level (IN)"
