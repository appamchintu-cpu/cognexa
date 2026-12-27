"""In-depth, product-aware Trend Intelligence service and provider architecture."""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import re
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from . import api_keys
from .ai_config import chat as ai_chat
from .db import get_business, path as db_path
from .memory import memory
from .scope import ensure_product
from .search_service import SearchProviderError, search_service as tavily_provider

logger = logging.getLogger("marketmind.trend_intel")

SUGGESTED_TOPICS = [
    "Embroidery",
    "Fashion",
    "Bakery",
    "Skincare",
    "Handmade jewellery",
    "Clothing",
    "Food products",
]

CACHE_TTLS = {
    "discovery": 3600,
    "tavily": 900,
    "youtube": 43200,  # 12 hours - YouTube quota is expensive (100 units/call)
    "searchapi": 3600,
    "serpapi": 3600,
    "google_trends": 3600,
}


def _read_env(name: str) -> str:
    val = api_keys.get_credential(name).strip()
    if val:
        return val
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() == name:
                return v.strip().strip('"').strip("'")
    return ""


def _key_pool(name: str) -> list[str]:
    """Candidate server keys for one provider (rotation pool, cooldowns applied)."""
    return api_keys.get_credential_pool(name)


def _with_key_fallback(key_name: str, fn: Any) -> Any:
    """Call fn(key) across the provider's key pool, rotating past rejected/quota-hit keys."""
    keys = _key_pool(key_name)
    if not keys:
        raise SearchProviderError(f"{key_name} is not configured", status_code=503, code="missing_credentials")
    last_err: SearchProviderError | None = None
    for key in keys:
        try:
            return fn(key)
        except SearchProviderError as exc:
            if exc.status_code in (401, 402, 403, 429, 502, 504):
                api_keys.mark_key_failed(key_name, key, exc.status_code)
                last_err = exc
                continue
            raise
    raise last_err or SearchProviderError(f"All {key_name} keys failed", status_code=502, code="provider_error")


def _redact(text: str, *secrets: str) -> str:
    out = text
    for sec in secrets:
        if sec and sec in out:
            out = out.replace(sec, "[REDACTED]")
    return out


def _http_get_json(url: str, timeout_s: float = 12.0, retries: int = 2, secret: str = "") -> dict[str, Any]:
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "MarketMind/1.0"})
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            msg = _redact(f"HTTP {exc.code}: {exc.reason}", secret)
            if exc.code == 401:
                raise SearchProviderError(msg, status_code=401, code="invalid_credentials") from exc
            if exc.code in (429, 403):
                raise SearchProviderError(msg, status_code=exc.code, code="quota_exhausted" if exc.code == 429 else "forbidden") from exc
            last_exc = SearchProviderError(msg, status_code=exc.code, code="provider_http_error")
            if exc.code < 500:
                raise last_exc from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last_exc = SearchProviderError(_redact(str(exc), secret), status_code=502, code="provider_network_error")
        if attempt < retries:
            time.sleep(0.5 * (2**attempt))
    raise last_exc or SearchProviderError("Provider request failed", status_code=502, code="provider_error")


def ensure_tables() -> None:
    with sqlite3.connect(db_path(), timeout=10) as conn:
        conn.execute("PRAGMA busy_timeout=10000")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS trend_intel_observations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL DEFAULT 'default',
                business_id INTEGER NOT NULL,
                product_id INTEGER,
                seed_topic TEXT NOT NULL,
                related_topic TEXT NOT NULL,
                provider TEXT NOT NULL,
                metric_type TEXT NOT NULL,
                metric_value REAL,
                metric_label TEXT NOT NULL DEFAULT '',
                geography TEXT NOT NULL DEFAULT '',
                period_start TEXT NOT NULL,
                period_end TEXT NOT NULL,
                granularity TEXT NOT NULL DEFAULT 'weekly',
                retrieved_at TEXT NOT NULL,
                metadata_json TEXT NOT NULL DEFAULT '{}',
                UNIQUE(user_id, business_id, product_id, seed_topic, related_topic, provider, metric_type, period_start, period_end, granularity)
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_ti_obs_scope ON trend_intel_observations(user_id, business_id, product_id, seed_topic, granularity)"
        )
        # Old provider responses stored human-readable labels, which sort
        # alphabetically and corrupt the graph chronology.
        conn.execute(
            "DELETE FROM trend_intel_observations WHERE period_start NOT GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'"
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS trend_intel_cache (
                cache_key TEXT PRIMARY KEY,
                user_id TEXT NOT NULL DEFAULT 'default',
                business_id INTEGER NOT NULL,
                product_id INTEGER,
                provider TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                fetched_at REAL NOT NULL,
                expires_at REAL NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS trend_intel_youtube_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL DEFAULT 'default',
                business_id INTEGER NOT NULL,
                product_id INTEGER,
                video_id TEXT NOT NULL,
                view_count INTEGER NOT NULL,
                captured_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_ti_yt_snap ON trend_intel_youtube_snapshots(user_id, business_id, product_id, video_id, captured_at)"
        )


def _cache_key(user_id: str, business_id: int, product_id: int | None, provider: str, params: dict[str, Any]) -> str:
    raw = json.dumps(
        {"u": user_id, "b": business_id, "p": product_id, "prov": provider, "q": params},
        sort_keys=True,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _cache_get(key: str, ignore_expiry: bool = False) -> Any | None:
    ensure_tables()
    now = time.time()
    with sqlite3.connect(db_path(), timeout=10) as conn:
        row = conn.execute(
            "SELECT payload_json, expires_at FROM trend_intel_cache WHERE cache_key = ?",
            (key,),
        ).fetchone()
    if not row:
        return None
    if not ignore_expiry and float(row[1]) <= now:
        return None
    try:
        return json.loads(row[0])
    except json.JSONDecodeError:
        return None


def _cache_set(user_id: str, business_id: int, product_id: int | None, provider: str, key: str, payload: Any, ttl_s: int) -> None:
    ensure_tables()
    now = time.time()
    with sqlite3.connect(db_path(), timeout=10) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO trend_intel_cache
            (cache_key, user_id, business_id, product_id, provider, payload_json, fetched_at, expires_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (key, user_id, business_id, product_id, provider, json.dumps(payload), now, now + ttl_s),
        )


class TrendProvider(ABC):
    name: str = "base"

    @abstractmethod
    def status(self) -> dict[str, Any]: ...


class GoogleTrendsProvider(TrendProvider):
    """Interface for official Google Trends API alpha (explicitly unavailable without alpha credentials)."""

    name = "google_trends"

    def status(self) -> dict[str, Any]:
        key = _key_pool("GOOGLE_TRENDS_API_KEY")
        if not key:
            return {
                "provider": self.name,
                "label": "Google Trends (Official API Alpha)",
                "configured": False,
                "available": False,
                "status": "unavailable",
                "reason": "Official Google Trends API alpha credentials (GOOGLE_TRENDS_API_KEY) are not configured.",
            }
        # Official Google Trends API alpha endpoint is not generally accessible without whitelisted alpha config.
        endpoint = _read_env("GOOGLE_TRENDS_API_URL")
        if not endpoint:
            return {
                "provider": self.name,
                "label": "Google Trends (Official API Alpha)",
                "configured": True,
                "available": False,
                "status": "unavailable",
                "reason": "GOOGLE_TRENDS_API_URL is not configured for official Google Trends API alpha.",
            }
        return {
            "provider": self.name,
            "label": "Google Trends (Official API Alpha)",
            "configured": True,
            "available": True,
            "status": "connected",
            "reason": "Official Google Trends API alpha configured.",
        }

    def fetch(self, topics: list[str], geo: str, range_days: int, granularity: str) -> dict[str, Any]:
        st = self.status()
        if not st["available"]:
            return {"status": "unavailable", "reason": st["reason"], "timeline": [], "related_topics": []}
        return {"status": "unavailable", "reason": "Official Google Trends API alpha client not provisioned.", "timeline": [], "related_topics": []}


class YouTubeProvider(TrendProvider):
    name = "youtube"

    def status(self) -> dict[str, Any]:
        keys = _key_pool("YOUTUBE_API_KEY")
        return {
            "provider": self.name,
            "label": "YouTube Data API v3",
            "configured": bool(keys),
            "available": bool(keys),
            "status": "connected" if keys else "not_configured",
            "reason": f"YouTube Data API v3 configured ({len(keys)} key(s))." if keys else "YOUTUBE_API_KEY is not configured.",
        }

    def search_videos(self, query: str, max_results: int = 8, order: str = "viewCount", published_after: str | None = None) -> list[dict[str, Any]]:
        return _with_key_fallback(
            "YOUTUBE_API_KEY",
            lambda key: self._search_videos_with_key(key, query, max_results, order, published_after),
        )

    def _search_videos_with_key(
        self, key: str, query: str, max_results: int = 8, order: str = "viewCount", published_after: str | None = None
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {
            "part": "snippet",
            "type": "video",
            "q": query,
            "maxResults": max(1, min(max_results, 15)),
            "order": order,
            "key": key,
        }
        if published_after:
            params["publishedAfter"] = published_after
        search_url = f"https://www.googleapis.com/youtube/v3/search?{urllib.parse.urlencode(params)}"
        search_data = _http_get_json(search_url, timeout_s=12.0, retries=1, secret=key)
        video_ids = [
            item.get("id", {}).get("videoId")
            for item in search_data.get("items", [])
            if isinstance(item, dict) and item.get("id", {}).get("videoId")
        ]
        if not video_ids:
            return []

        stats_params = urllib.parse.urlencode({"part": "snippet,statistics", "id": ",".join(video_ids), "key": key})
        stats_url = f"https://www.googleapis.com/youtube/v3/videos?{stats_params}"
        stats_data = _http_get_json(stats_url, timeout_s=12.0, retries=1, secret=key)
        normalized: list[dict[str, Any]] = []
        for item in stats_data.get("items", []):
            vid = str(item.get("id") or "")
            snippet = item.get("snippet") or {}
            stats = item.get("statistics") or {}
            thumbs = snippet.get("thumbnails") or {}
            thumb_url = (thumbs.get("medium") or thumbs.get("high") or thumbs.get("default") or {}).get("url", "")
            view_count = int(stats["viewCount"]) if str(stats.get("viewCount", "")).isdigit() else None
            like_count = int(stats["likeCount"]) if str(stats.get("likeCount", "")).isdigit() else None
            comment_count = int(stats["commentCount"]) if str(stats.get("commentCount", "")).isdigit() else None
            normalized.append(
                {
                    "video_id": vid,
                    "title": str(snippet.get("title") or "").strip(),
                    "channel_title": str(snippet.get("channelTitle") or "").strip(),
                    "thumbnail": thumb_url,
                    "published_at": str(snippet.get("publishedAt") or "").strip(),
                    "view_count": view_count,
                    "like_count": like_count,
                    "comment_count": comment_count,
                    "url": f"https://www.youtube.com/watch?v={vid}" if vid else "",
                    "ranking_type": "most_viewed" if order == "viewCount" else "recent_relevant",
                }
            )
        return normalized


class TavilyTrendProvider(TrendProvider):
    name = "tavily"

    def status(self) -> dict[str, Any]:
        ok = tavily_provider.is_configured()
        return {
            "provider": self.name,
            "label": "Tavily Web & News Research",
            "configured": ok,
            "available": ok,
            "status": "connected" if ok else "not_configured",
            "reason": "Tavily API key configured." if ok else "TAVILY_API_KEY is not configured.",
        }

    def research(self, seed_topic: str, context: dict[str, Any], range_days: int) -> dict[str, Any]:
        if not tavily_provider.is_configured():
            raise SearchProviderError("TAVILY_API_KEY is not configured", status_code=503, code="missing_credentials")
        geo = str(context.get("target_market") or context.get("business_locality") or "").strip()
        audience = str(context.get("target_audience") or "").strip()
        q_articles = " ".join(p for p in [seed_topic, context.get("product_category") or "", "trends designs opportunities", geo] if p).strip()
        q_discussions = " ".join(p for p in [seed_topic, audience, "customer demand market trends", geo] if p).strip()

        web_res = tavily_provider.search_web(q_articles, max_results=6, search_depth="basic")
        news_res = tavily_provider.search_news(q_discussions, max_results=5, days=min(max(range_days, 1), 30))

        articles = [
            {
                "title": r.get("title") or r.get("url") or "Untitled",
                "url": r.get("url") or "",
                "published_date": r.get("published_date") or None,
                "summary": (r.get("content") or "")[:320],
                "score": r.get("score"),
                "category": "industry_article",
            }
            for r in (web_res.get("results") or [])
            if r.get("title") or r.get("url")
        ]
        news = [
            {
                "title": r.get("title") or r.get("url") or "Untitled",
                "url": r.get("url") or "",
                "published_date": r.get("published_date") or None,
                "summary": (r.get("content") or "")[:320],
                "score": r.get("score"),
                "category": "news_and_discussions",
            }
            for r in (news_res.get("results") or [])
            if r.get("title") or r.get("url")
        ]
        return {"articles": articles, "news": news}


class SearchApiProvider(TrendProvider):
    """Optional SearchApi provider for Google Trends timeseries & related queries."""

    name = "searchapi"

    def status(self) -> dict[str, Any]:
        keys = _key_pool("SEARCHAPI_API_KEY")
        return {
            "provider": self.name,
            "label": "SearchApi (Optional Google Trends)",
            "configured": bool(keys),
            "available": bool(keys),
            "status": "connected" if keys else "not_configured",
            "reason": f"SearchApi configured ({len(keys)} key(s))." if keys else "SEARCHAPI_API_KEY is not configured.",
        }

    def fetch_trends(self, topics: list[str], geo: str, range_days: int) -> dict[str, Any]:
        return _with_key_fallback(
            "SEARCHAPI_API_KEY",
            lambda key: self._fetch_trends_with_key(key, topics, geo, range_days),
        )

    def _fetch_trends_with_key(self, key: str, topics: list[str], geo: str, range_days: int) -> dict[str, Any]:
        date_param = "today 1-m" if range_days <= 30 else ("today 3-m" if range_days <= 90 else "today 12-m")
        q = ",".join([t.strip() for t in topics[:4] if t.strip()])
        ts_params = {
            "engine": "google_trends",
            "q": q,
            "data_type": "TIMESERIES",
            "date": date_param,
            "api_key": key,
        }
        if geo and len(geo) == 2:
            ts_params["geo"] = geo.upper()
        ts_url = f"https://www.searchapi.io/api/v1/search?{urllib.parse.urlencode(ts_params)}"
        ts_data = _http_get_json(ts_url, timeout_s=12.0, retries=1, secret=key)

        timeline: list[dict[str, Any]] = []
        for pt in (ts_data.get("interest_over_time") or {}).get("timeline_data", []):
            date_str = str(pt.get("date") or "").strip()
            for val_entry in pt.get("values", []):
                q_name = str(val_entry.get("query") or q).strip()
                raw_v = val_entry.get("extracted_value")
                if isinstance(raw_v, (int, float)):
                    timeline.append({"topic": q_name, "date": date_str, "value": float(raw_v), "source": "searchapi"})

        related: list[dict[str, Any]] = []
        rq_params = dict(ts_params)
        rq_params["data_type"] = "RELATED_QUERIES"
        rq_params["q"] = topics[0]
        rq_url = f"https://www.searchapi.io/api/v1/search?{urllib.parse.urlencode(rq_params)}"
        try:
            rq_data = _http_get_json(rq_url, timeout_s=10.0, retries=0, secret=key)
            for bucket, cls in (("rising", "rising"), ("top", "stable")):
                for item in ((rq_data.get("related_queries") or {}).get(bucket) or [])[:8]:
                    related.append(
                        {
                            "topic": str(item.get("query") or "").strip(),
                            "index_value": item.get("extracted_value"),
                            "classification": cls,
                            "source": "searchapi",
                        }
                    )
        except SearchProviderError:
            pass
        return {"timeline": timeline, "related": related}


class SerpApiGoogleTrendsProvider(TrendProvider):
    """Primary Google Trends provider backed by SerpApi (https://serpapi.com/search, engine=google_trends)."""

    name = "serpapi"
    endpoint = "https://serpapi.com/search"

    def status(self) -> dict[str, Any]:
        keys = _key_pool("SERPAPI_API_KEY")
        return {
            "provider": self.name,
            "label": "SerpApi (Google Trends)",
            "configured": bool(keys),
            "available": bool(keys),
            "status": "connected" if keys else "not_configured",
            "reason": f"SerpApi configured for Google Trends ({len(keys)} key(s))." if keys else "SERPAPI_API_KEY is not configured.",
        }

    @staticmethod
    def resolve_geo_context(context: dict[str, Any]) -> dict[str, str]:
        raw_loc = " ".join(
            str(context.get(k) or "") for k in ("target_market", "business_locality")
        ).strip().lower()
        in_markers = (
            "india", "hyderabad", "telangana", "kothapet", "mumbai", "delhi",
            "bengaluru", "bangalore", "chennai", "kolkata", "pune", "jaipur", "ahmedabad",
        )
        if any(m in raw_loc for m in in_markers) or raw_loc == "in":
            return {"geo": "IN", "hl": "en", "geography_scope": "India-level (IN)"}
        tokens = [t.strip().upper() for t in re.split(r"[\s,]+", raw_loc) if len(t.strip()) == 2 and t.strip().isalpha()]
        if tokens:
            code = tokens[0]
            return {"geo": code, "hl": "en", "geography_scope": f"{code}-level ({code})"}
        return {"geo": "", "hl": "en", "geography_scope": "Worldwide"}

    @staticmethod
    def date_param(range_days: int) -> str:
        if range_days <= 30:
            return "today 1-m"
        if range_days <= 90:
            return "today 3-m"
        if range_days <= 365:
            return "today 12-m"
        return "today 5-y"

    @staticmethod
    def build_params(
        q: str,
        data_type: str,
        geo: str,
        date_param: str,
        hl: str,
        api_key: str,
    ) -> dict[str, str]:
        params = {
            "engine": "google_trends",
            "q": q,
            "data_type": data_type,
            "date": date_param,
            "hl": hl or "en",
            "api_key": api_key,
        }
        if geo:
            params["geo"] = geo
        return params

    @staticmethod
    def _normalize_date(pt: dict[str, Any]) -> str:
        ts = pt.get("timestamp")
        if ts is not None and str(ts).isdigit():
            return datetime.fromtimestamp(int(ts), tz=timezone.utc).strftime("%Y-%m-%d")
        raw_date = str(pt.get("date") or "").strip()
        if re.match(r"^\d{4}-\d{2}-\d{2}$", raw_date):
            return raw_date
        # Google returns weekly labels such as "Aug 2–8, 2026", "Dec 20 – 26, 2026",
        # "Nov 29 – Dec 5, 2026", and "Dec 27, 2026 – Jan 2, 2027". The year may sit
        # on the range start or the range end; parse the first month/day with that year.
        match = re.match(
            r"^([A-Za-z]+)\s+(\d{1,2})(?:,\s*(\d{4}))?(?:\s*[–-].*?)?(?:,\s*(\d{4}))?$",
            raw_date,
        )
        if match:
            month, day, start_year, end_year = match.groups()
            year = start_year or end_year
            if year:
                for fmt in ("%b %d %Y", "%B %d %Y"):
                    try:
                        return datetime.strptime(f"{month} {day} {year}", fmt).strftime("%Y-%m-%d")
                    except ValueError:
                        continue
        for fmt in ("%b %d, %Y", "%B %d, %Y"):
            try:
                return datetime.strptime(raw_date, fmt).strftime("%Y-%m-%d")
            except ValueError:
                continue
        return raw_date

    def _call(self, params: dict[str, str], api_key: str) -> dict[str, Any]:
        url = f"{self.endpoint}?{urllib.parse.urlencode(params)}"
        data = _http_get_json(url, timeout_s=12.0, retries=1, secret=api_key)
        if isinstance(data, dict) and data.get("error"):
            err_msg = _redact(str(data["error"]), api_key)
            low = err_msg.lower()
            code = "invalid_credentials" if "invalid api key" in low else ("quota_exhausted" if "limit" in low or "credit" in low else "provider_error")
            status = 401 if code == "invalid_credentials" else (429 if code == "quota_exhausted" else 502)
            raise SearchProviderError(err_msg, status_code=status, code=code)
        return data

    def normalize_timeseries(self, raw: dict[str, Any], default_topic: str, geo_scope: str) -> list[dict[str, Any]]:
        timeline: list[dict[str, Any]] = []
        for pt in (raw.get("interest_over_time") or {}).get("timeline_data", []):
            if not isinstance(pt, dict):
                continue
            period_date = self._normalize_date(pt)
            if not period_date:
                continue
            for val_entry in pt.get("values", []):
                if not isinstance(val_entry, dict):
                    continue
                q_name = str(val_entry.get("query") or default_topic).strip()
                raw_v = val_entry.get("extracted_value")
                if raw_v is None and str(val_entry.get("value") or "").isdigit():
                    raw_v = int(val_entry["value"])
                if isinstance(raw_v, (int, float)):
                    timeline.append(
                        {
                            "topic": q_name,
                            "date": period_date,
                            "raw_date_label": str(pt.get("date") or period_date),
                            "value": float(raw_v),
                            "geography": geo_scope,
                            "source": "serpapi",
                        }
                    )
        return timeline

    def normalize_related_queries(self, raw: dict[str, Any], geo_scope: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        rq = raw.get("related_queries") or {}
        for bucket, cls in (("rising", "rising"), ("top", "top")):
            for idx, item in enumerate((rq.get(bucket) or [])[:10], start=1):
                if not isinstance(item, dict):
                    continue
                query_txt = str(item.get("query") or "").strip()
                if not query_txt:
                    continue
                out.append(
                    {
                        "topic": query_txt,
                        "value": item.get("value"),
                        "extracted_value": item.get("extracted_value"),
                        "classification": cls,
                        "rank": idx,
                        "geography": geo_scope,
                        "source": "serpapi_related_queries",
                    }
                )
        return out

    def normalize_related_topics(self, raw: dict[str, Any], geo_scope: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        rt = raw.get("related_topics") or {}
        for bucket, cls in (("rising", "rising"), ("top", "top")):
            for idx, item in enumerate((rt.get(bucket) or [])[:10], start=1):
                if not isinstance(item, dict):
                    continue
                topic_obj = item.get("topic") or {}
                title = str(topic_obj.get("title") or item.get("title") or "").strip()
                if not title:
                    continue
                out.append(
                    {
                        "topic": title,
                        "topic_type": str(topic_obj.get("type") or "").strip(),
                        "value": item.get("value"),
                        "extracted_value": item.get("extracted_value"),
                        "classification": cls,
                        "rank": idx,
                        "geography": geo_scope,
                        "source": "serpapi_related_topics",
                    }
                )
        return out

    def normalize_geo_map(self, raw: dict[str, Any], geo_scope: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        regions = raw.get("interest_by_region") or raw.get("compared_breakdown_by_region") or []
        for item in regions[:15]:
            if not isinstance(item, dict):
                continue
            loc = str(item.get("location") or "").strip()
            if not loc:
                continue
            val = item.get("extracted_value")
            if val is None and isinstance(item.get("values"), list) and item["values"]:
                val = item["values"][0].get("extracted_value")
            out.append(
                {
                    "location": loc,
                    "geo_code": str(item.get("geo") or "").strip(),
                    "value": float(val) if isinstance(val, (int, float)) else None,
                    "max_value_index": item.get("max_value_index"),
                    "geography_level": geo_scope,
                    "source": "serpapi_geo_map_0",
                }
            )
        return out

    def fetch_trends(self, topics: list[str], context: dict[str, Any], range_days: int) -> dict[str, Any]:
        geo_ctx = self.resolve_geo_context(context)
        geo = geo_ctx["geo"]
        hl = geo_ctx["hl"]
        geo_scope = geo_ctx["geography_scope"]
        d_param = self.date_param(range_days)

        # SerpApi uses commas as query separators; business/product names may contain commas.
        clean_topics = [re.sub(r"\s*,\s*", " ", str(t)).strip() for t in topics if t and str(t).strip()]
        clean_topics = [t for t in clean_topics if t][:5]
        seed = clean_topics[0] if clean_topics else "Embroidery"
        q_multi = ",".join(clean_topics)

        ts_raw = _with_key_fallback(
            "SERPAPI_API_KEY",
            lambda key: self._call(self.build_params(q_multi, "TIMESERIES", geo, d_param, hl, key), key),
        )
        timeline = self.normalize_timeseries(ts_raw, seed, geo_scope)

        # Multi-topic comparison often returns an empty timeline; retry the seed alone.
        if not timeline and len(clean_topics) > 1:
            ts_single = _with_key_fallback(
                "SERPAPI_API_KEY",
                lambda key: self._call(self.build_params(seed, "TIMESERIES", geo, d_param, hl, key), key),
            )
            timeline = self.normalize_timeseries(ts_single, seed, geo_scope)

        related_queries: list[dict[str, Any]] = []
        related_topics: list[dict[str, Any]] = []
        regional_interest: list[dict[str, Any]] = []
        sub_errors: list[str] = []

        for dt, handler in (
            ("RELATED_QUERIES", lambda r: related_queries.extend(self.normalize_related_queries(r, geo_scope))),
            ("RELATED_TOPICS", lambda r: related_topics.extend(self.normalize_related_topics(r, geo_scope))),
            ("GEO_MAP_0", lambda r: regional_interest.extend(self.normalize_geo_map(r, geo_scope))),
        ):
            try:
                # Rotate keys per sub-call. A 429 here used to be swallowed and never hit fallback.
                sub_raw = _with_key_fallback(
                    "SERPAPI_API_KEY",
                    lambda key, _dt=dt: self._call(self.build_params(seed, _dt, geo, d_param, hl, key), key),
                )
                handler(sub_raw)
            except SearchProviderError as exc:
                sub_errors.append(f"{dt}: {exc}")

        return {
            "geography_scope": geo_scope,
            "date_param": d_param,
            "timeline": timeline,
            "related_queries": related_queries,
            "related_topics": related_topics,
            "regional_interest": regional_interest,
            "partial_errors": sub_errors,
        }


google_trends_provider = GoogleTrendsProvider()
serpapi_provider = SerpApiGoogleTrendsProvider()
youtube_provider = YouTubeProvider()
tavily_trend_provider = TavilyTrendProvider()
searchapi_provider = SearchApiProvider()


def _trends_from_searchapi(topics: list[str], geo: str, range_days: int, geo_scope: str) -> dict[str, Any]:
    """Normalize a SearchApi Google Trends payload into the SerpApi response shape."""
    raw = searchapi_provider.fetch_trends(topics, geo, range_days)
    timeline = [
        {
            "topic": str(pt.get("topic") or topics[0]).strip(),
            "date": serpapi_provider._normalize_date(pt),
            "raw_date_label": str(pt.get("date") or "").strip(),
            "value": float(pt["value"]),
            "geography": geo_scope,
            "source": "searchapi",
        }
        for pt in raw.get("timeline", [])
        if pt.get("date") and isinstance(pt.get("value"), (int, float))
    ]
    related_queries = [
        {
            "topic": str(item.get("topic") or "").strip(),
            "value": item.get("index_value"),
            "extracted_value": item.get("index_value"),
            "classification": "rising" if item.get("classification") == "rising" else "top",
            "rank": idx,
            "geography": geo_scope,
            "source": "searchapi_related_queries",
        }
        for idx, item in enumerate(raw.get("related", []), start=1)
        if str(item.get("topic") or "").strip()
    ]
    return {
        "geography_scope": geo_scope,
        "date_param": serpapi_provider.date_param(range_days),
        "timeline": timeline,
        "related_queries": related_queries,
        "related_topics": [],
        "regional_interest": [],
        "partial_errors": [],
    }


def get_provider_statuses() -> list[dict[str, Any]]:
    return [
        serpapi_provider.status(),
        google_trends_provider.status(),
        youtube_provider.status(),
        tavily_trend_provider.status(),
        searchapi_provider.status(),
    ]


def load_business_context(business_id: int, product_id: int | None) -> dict[str, Any]:
    business = get_business(business_id)
    if not business:
        raise ValueError("Business not found")
    product = None
    if product_id is not None:
        product = ensure_product(business_id, product_id)
        if not product:
            raise ValueError("Product not found")
    return {
        "business_id": business_id,
        "product_id": product_id,
        "business_name": business.get("name") or "",
        "business_category": business.get("category") or "",
        "business_locality": business.get("location") or "",
        "business_goals": business.get("goal") or "",
        "product_name": (product or {}).get("name") or business.get("products") or "",
        "product_description": (product or {}).get("description") or "",
        "product_category": (product or {}).get("category") or business.get("category") or "",
        "product_features": (product or {}).get("positioning") or "",
        "target_audience": (product or {}).get("target_audience") or business.get("audience") or "",
        "target_market": (product or {}).get("target_geography") or business.get("location") or "",
    }


def _fallback_subtopics(seed_topic: str, context: dict[str, Any]) -> list[str]:
    seed = seed_topic.strip()
    cat = str(context.get("product_category") or "").strip()
    prod = str(context.get("product_name") or "").strip()
    loc = str(context.get("target_market") or context.get("business_locality") or "").strip()
    candidates = [
        seed,
        f"{seed} designs" if "design" not in seed.lower() else f"{seed} patterns",
        f"{seed} trends 2026",
        f"{seed} {cat}".strip() if cat and cat.lower() not in seed.lower() else f"custom {seed}",
        f"{seed} {loc}".strip() if loc else f"popular {seed}",
        f"{prod} {seed}".strip() if prod and prod.lower() not in seed.lower() else f"handmade {seed}",
    ]
    seen: set[str] = set()
    out: list[str] = []
    for c in candidates:
        k = c.lower()
        if c and k not in seen:
            seen.add(k)
            out.append(c)
    return out[:6]


def _normalize_seed_for_trends(raw_seed: str) -> str:
    """Strip business-specific words to extract a trend-searchable category term."""
    seed = raw_seed.strip()
    # Remove common business suffixes that don't appear in Google Trends
    for suffix in [" Works", " Studio", " Services", " Shop", " Store", " Company", " Co.", " Inc.", " LLC"]:
        if seed.endswith(suffix):
            seed = seed[:-len(suffix)].strip()
    # Remove possessive forms
    seed = re.sub(r"'s\s+", " ", seed)
    return seed or raw_seed


def discover_topics(
    user_id: str,
    business_id: int,
    product_id: int | None,
    seed_topic: str,
) -> dict[str, Any]:
    context = load_business_context(business_id, product_id)
    raw_seed = (seed_topic or "").strip() or context["product_name"] or context["business_category"] or "Embroidery"
    seed = _normalize_seed_for_trends(raw_seed)
    ck = _cache_key(user_id, business_id, product_id, "discovery", {"seed": seed.lower()})
    cached = _cache_get(ck)
    if cached:
        return cached

    subtopics: list[str] = []
    source = "deterministic_fallback"
    prompt = [
        {
            "role": "system",
            "content": (
                "Generate 6 to 8 realistic, specific market search subtopics/queries in English for the given seed topic and business context. "
                "Return ONLY valid JSON: {\"subtopics\": [\"string\", ...]}. "
                "Do not invent fake trend scores or volume numbers."
            ),
        },
        {
            "role": "user",
            "content": json.dumps({"seed_topic": seed, "business_context": context}),
        },
    ]
    try:
        raw = ai_chat(prompt, temperature=0.3)
        if raw:
            m = re.search(r"\{.*\}", raw, re.DOTALL)
            if m:
                parsed = json.loads(m.group(0))
                raw_subs = parsed.get("subtopics") or []
                if isinstance(raw_subs, list):
                    subtopics = [str(s).strip() for s in raw_subs if str(s or "").strip()][:8]
                    if subtopics:
                        source = "ai_gateway"
    except Exception as exc:
        logger.warning("topic_discovery_ai_fallback err=%s", exc.__class__.__name__)

    if not subtopics:
        subtopics = _fallback_subtopics(seed, context)

    result = {
        "seed_topic": seed,
        "suggested_topics": SUGGESTED_TOPICS,
        "subtopics": subtopics,
        "discovery_source": source,
        "context": context,
    }
    _cache_set(user_id, business_id, product_id, "discovery", ck, result, CACHE_TTLS["discovery"])
    return result


def _store_observations(
    user_id: str,
    business_id: int,
    product_id: int | None,
    seed_topic: str,
    observations: list[dict[str, Any]],
    granularity: str,
    geography: str,
) -> int:
    if not observations:
        return 0
    ensure_tables()
    now = datetime.now(timezone.utc).isoformat()
    inserted = 0
    with sqlite3.connect(db_path(), timeout=10) as conn:
        for obs in observations:
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO trend_intel_observations
                (user_id, business_id, product_id, seed_topic, related_topic, provider, metric_type,
                 metric_value, metric_label, geography, period_start, period_end, granularity, retrieved_at, metadata_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    business_id,
                    product_id,
                    seed_topic,
                    obs["related_topic"],
                    obs["provider"],
                    obs["metric_type"],
                    obs.get("metric_value"),
                    obs.get("metric_label", ""),
                    geography,
                    obs["period_start"],
                    obs["period_end"],
                    granularity,
                    now,
                    json.dumps(obs.get("metadata") or {}),
                ),
            )
            if cur.rowcount > 0:
                inserted += 1
    return inserted


async def get_single_topic_timeseries(
    user_id: str,
    business_id: int,
    product_id: int | None,
    topic: str,
    range_days: int,
    granularity: str,
    geo: str,
    geo_scope: str,
) -> dict[str, Any]:
    """Lightweight 1-credit fetch: return cached or fresh TIMESERIES for one topic."""
    ensure_tables()
    
    # Check if we already have data for this topic (seed_topic or related_topic)
    series = await asyncio.to_thread(_aggregate_series, user_id, business_id, product_id, topic, granularity, range_days, check_related=True)
    if series:
        return {
            "topic": topic,
            "geography_scope": geo_scope,
            "time_series": series,
            "cached": True,
        }
    
    # Not in DB - fetch from SerpApi, falling back to SearchApi when all SerpApi keys fail.
    serpapi_keys = _key_pool("SERPAPI_API_KEY")
    if not serpapi_keys and not searchapi_provider.status().get("available"):
        raise RuntimeError("SerpApi/SearchApi not configured - cannot fetch new topic timeseries")

    try:
        source = "serpapi"
        timeline: list[dict[str, Any]] | None = None
        if serpapi_keys:
            try:
                date_param = serpapi_provider.date_param(range_days)
                result = await asyncio.to_thread(
                    lambda: _with_key_fallback(
                        "SERPAPI_API_KEY",
                        lambda key: serpapi_provider._call(
                            serpapi_provider.build_params(topic, "TIMESERIES", geo, date_param, "en", key), key
                        ),
                    )
                )
                timeline = serpapi_provider.normalize_timeseries(result, topic, geo_scope)
            except SearchProviderError:
                if not searchapi_provider.status().get("available"):
                    raise

        if timeline is None:
            source = "searchapi"
            fallback = await asyncio.to_thread(_trends_from_searchapi, [topic], geo, range_days, geo_scope)
            timeline = fallback["timeline"]

        # Normalize and store observations
        obs_to_store = [
            {
                "related_topic": pt["topic"],
                "provider": source,
                "metric_type": "relative_interest_index",
                "metric_value": pt["value"],
                "metric_label": "Relative search interest index (0-100)",
                "period_start": pt["date"],
                "period_end": pt["date"],
                "metadata": {},
            }
            for pt in timeline
        ]
        await asyncio.to_thread(_store_observations, user_id, business_id, product_id, topic, obs_to_store, "weekly", geo_scope)
        
        series = await asyncio.to_thread(_aggregate_series, user_id, business_id, product_id, topic, granularity, range_days)
        return {
            "topic": topic,
            "geography_scope": geo_scope,
            "time_series": series,
            "cached": False,
        }
    except SearchProviderError as exc:
        # Catch all provider errors (429 rate limit, 400/403 bad request, etc) and return cached data
        series = await asyncio.to_thread(_aggregate_series, user_id, business_id, product_id, topic, granularity, range_days, check_related=True)
        return {
            "topic": topic,
            "geography_scope": geo_scope,
            "time_series": series or [],
            "cached": True,
            "rate_limited": exc.status_code == 429,
            "error": str(exc),
        }


def _aggregate_series(
    user_id: str,
    business_id: int,
    product_id: int | None,
    seed_topic: str,
    granularity: str,
    range_days: int = 365,
    check_related: bool = False,
) -> list[dict[str, Any]]:
    ensure_tables()
    cutoff = (datetime.now(timezone.utc) - timedelta(days=range_days)).strftime("%Y-%m-%d")
    with sqlite3.connect(db_path(), timeout=10) as conn:
        conn.row_factory = sqlite3.Row
        prod_clause = "product_id = ?" if product_id is not None else "product_id IS NULL"
        base_params: tuple[Any, ...] = (
            (user_id, business_id, product_id, seed_topic, cutoff)
            if product_id is not None
            else (user_id, business_id, seed_topic, cutoff)
        )
        
        # Check seed_topic first
        rows = conn.execute(
            f"""
            SELECT related_topic, period_start, metric_value, provider, metric_label, geography
            FROM trend_intel_observations
            WHERE user_id = ? AND business_id = ? AND {prod_clause} AND seed_topic = ?
              AND granularity = 'weekly' AND metric_value IS NOT NULL AND period_start >= ?
            ORDER BY period_start ASC
            """,
            base_params,
        ).fetchall()
        
        # If check_related enabled and no results, also check WHERE related_topic = ? (case-insensitive)
        if not rows and check_related:
            rows = conn.execute(
                f"""
                SELECT related_topic, period_start, metric_value, provider, metric_label, geography
                FROM trend_intel_observations
                WHERE user_id = ? AND business_id = ? AND {prod_clause} AND LOWER(related_topic) = LOWER(?)
                  AND granularity = 'weekly' AND metric_value IS NOT NULL AND period_start >= ?
                ORDER BY period_start ASC
                """,
                base_params,
            ).fetchall()
        
        if not rows and granularity != "weekly":
            rows = conn.execute(
                f"""
                SELECT related_topic, period_start, metric_value, provider, metric_label, geography
                FROM trend_intel_observations
                WHERE user_id = ? AND business_id = ? AND {prod_clause} AND seed_topic = ?
                  AND granularity = ? AND metric_value IS NOT NULL AND period_start >= ?
                ORDER BY period_start ASC
                """,
                (*base_params[:-1], granularity, cutoff),
            ).fetchall()

    raw_list = [dict(r) for r in rows]
    if granularity != "monthly":
        return raw_list

    # Aggregate weekly observations into calendar months (YYYY-MM) while keeping weekly rows untouched in SQLite.
    buckets: dict[tuple[str, str], dict[str, Any]] = {}
    for row in raw_list:
        month_key = str(row["period_start"])[:7]
        if not re.match(r"^\d{4}-\d{2}$", month_key):
            month_key = str(row["period_start"])
        key = (row["related_topic"], month_key)
        entry = buckets.setdefault(
            key,
            {
                "related_topic": row["related_topic"],
                "period_start": month_key,
                "values": [],
                "provider": row["provider"],
                "metric_label": row["metric_label"],
                "geography": row.get("geography") or "",
            },
        )
        entry["values"].append(float(row["metric_value"]))

    aggregated: list[dict[str, Any]] = []
    for (_, _), b in sorted(buckets.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        vals = b["values"]
        aggregated.append(
            {
                "related_topic": b["related_topic"],
                "period_start": b["period_start"],
                "metric_value": round(sum(vals) / len(vals), 1),
                "provider": b["provider"],
                "metric_label": b["metric_label"],
                "geography": b["geography"],
            }
        )
    return aggregated


def restore_legacy_observations(
    user_id: str,
    business_id: int,
    product_id: int | None,
    seed_topic: str,
) -> int:
    """Copy one legacy chart series into an explicitly selected user scope."""
    if not user_id or user_id == "default" or not seed_topic.strip():
        return 0

    ensure_tables()
    product_clause = "product_id IS NULL" if product_id is None else "product_id = ?"
    product_params = () if product_id is None else (product_id,)
    with sqlite3.connect(db_path(), timeout=10) as conn:
        conn.row_factory = sqlite3.Row
        existing = conn.execute(
            f"SELECT 1 FROM trend_intel_observations WHERE user_id = ? AND business_id = ? AND {product_clause} AND seed_topic = ? LIMIT 1",
            (user_id, business_id, *product_params, seed_topic),
        ).fetchone()
        if existing:
            return 0

        copied = conn.execute(
            f"""
            INSERT OR IGNORE INTO trend_intel_observations (
                user_id, business_id, product_id, seed_topic, related_topic, provider,
                metric_type, metric_value, metric_label, geography, period_start,
                period_end, granularity, retrieved_at, metadata_json
            )
            SELECT ?, business_id, product_id, seed_topic, related_topic, provider,
                   metric_type, metric_value, metric_label, geography, period_start,
                   period_end, granularity, retrieved_at, metadata_json
            FROM trend_intel_observations
            WHERE user_id = 'default' AND business_id = ? AND {product_clause} AND seed_topic = ?
            """,
            (user_id, business_id, *product_params, seed_topic),
        )
        return copied.rowcount


def list_historical_observations(
    user_id: str,
    business_id: int,
    product_id: int | None = None,
    seed_topic: str | None = None,
    granularity: str = "weekly",
    limit: int = 100,
) -> list[dict[str, Any]]:
    ensure_tables()
    clauses = ["user_id = ?", "business_id = ?", "granularity = ?"]
    params: list[Any] = [user_id, business_id, granularity]
    if product_id is not None:
        clauses.append("product_id = ?")
        params.append(product_id)
    else:
        clauses.append("product_id IS NULL")
    if seed_topic:
        clauses.append("seed_topic = ?")
        params.append(seed_topic)
    params.append(max(1, min(limit, 250)))
    with sqlite3.connect(db_path(), timeout=10) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            f"SELECT * FROM trend_intel_observations WHERE {' AND '.join(clauses)} ORDER BY period_start DESC, id DESC LIMIT ?",
            tuple(params),
        ).fetchall()
    return [dict(r) for r in rows]


def _classify_related_topics(series_rows: list[dict[str, Any]], searchapi_related: list[dict[str, Any]], tavily_articles: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    by_topic: dict[str, list[float]] = {}
    for row in series_rows:
        t = row["related_topic"]
        if isinstance(row.get("metric_value"), (int, float)):
            by_topic.setdefault(t, []).append(float(row["metric_value"]))

    now_iso = datetime.now(timezone.utc).isoformat()
    related: list[dict[str, Any]] = []
    emerging: list[dict[str, Any]] = []

    for topic, vals in by_topic.items():
        latest = vals[-1]
        change_pct = None
        classification = "stable"
        if len(vals) >= 2 and vals[0] > 0:
            change_pct = round(((latest - vals[0]) / vals[0]) * 100.0, 1)
            if change_pct >= 15.0:
                classification = "rising"
            elif change_pct <= -15.0:
                classification = "declining"
        entry = {
            "topic": topic,
            "interest_index": round(latest, 1),
            "change_pct": change_pct,
            "classification": classification,
            "source": "relative_index",
            "updated_at": now_iso,
        }
        related.append(entry)
        if classification == "rising" and len(vals) >= 3:
            emerging.append(
                {
                    "topic": topic,
                    "recent_growth_pct": change_pct,
                    "data_points": len(vals),
                    "confidence": "sustained" if len(vals) >= 4 else "early",
                    "note": "Based on multi-period relative index observations.",
                }
            )

    for rq in searchapi_related:
        if rq.get("topic") and rq["topic"] not in by_topic:
            related.append(
                {
                    "topic": rq["topic"],
                    "interest_index": rq.get("extracted_value") if rq.get("extracted_value") is not None else rq.get("index_value"),
                    "change_pct": None,
                    "classification": rq.get("classification", "observed"),
                    "source": rq.get("source", "serpapi"),
                    "updated_at": now_iso,
                }
            )

    for art in tavily_articles:
        related.append(
            {
                "topic": art["title"],
                "interest_index": None,
                "change_pct": None,
                "classification": "observed",
                "source": "tavily",
                "url": art.get("url", ""),
                "updated_at": art.get("published_date") or now_iso,
            }
        )
    return related[:15], emerging[:6]


def _update_youtube_gaining(
    user_id: str,
    business_id: int,
    product_id: int | None,
    videos: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    if not videos:
        return []
    ensure_tables()
    now_iso = datetime.now(timezone.utc).isoformat()
    gaining: list[dict[str, Any]] = []
    with sqlite3.connect(db_path(), timeout=10) as conn:
        for v in videos:
            vid = v.get("video_id")
            views = v.get("view_count")
            if not vid or views is None:
                continue
            prev = conn.execute(
                """
                SELECT view_count, captured_at FROM trend_intel_youtube_snapshots
                WHERE user_id = ? AND business_id = ? AND product_id IS ? AND video_id = ?
                ORDER BY id DESC LIMIT 1
                """,
                (user_id, business_id, product_id, vid),
            ).fetchone()
            if prev and int(views) > int(prev[0]):
                gaining.append({**v, "previous_view_count": int(prev[0]), "view_delta": int(views) - int(prev[0])})
            conn.execute(
                """
                INSERT INTO trend_intel_youtube_snapshots (user_id, business_id, product_id, video_id, view_count, captured_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (user_id, business_id, product_id, vid, int(views), now_iso),
            )
    return gaining


def _generate_consolidated_insights(
    seed_topic: str,
    context: dict[str, Any],
    articles: list[dict[str, Any]],
    news: list[dict[str, Any]],
    videos: list[dict[str, Any]],
    related_topics: list[dict[str, Any]],
) -> dict[str, Any]:
    evidence = {
        "articles": [{"title": a["title"], "url": a["url"], "summary": a["summary"]} for a in articles[:6]],
        "news": [{"title": n["title"], "url": n["url"], "summary": n["summary"]} for n in news[:5]],
        "videos": [{"title": v["title"], "channel": v["channel_title"], "views": v["view_count"], "url": v["url"]} for v in videos[:6]],
        "related_topics": [{"topic": r["topic"], "source": r["source"], "classification": r["classification"]} for r in related_topics[:8]],
    }
    if not any(evidence.values()):
        return {
            "is_ai_generated": True,
            "summary": "No external evidence was retrieved yet to generate trend insights.",
            "sections": {},
            "recommendations": [],
        }

    prompt = [
        {
            "role": "system",
            "content": (
                "You are a Cognexa Trend Analyst. Always respond in English. Analyze ONLY the supplied retrieved evidence and active business/product context. "
                "Do NOT invent statistics, percentages, or sources not present in the evidence. "
                "Every insight and recommendation must cite supporting evidence titles/URLs from the input. "
                "Return ONLY valid JSON matching:\n"
                "{\n"
                '  "summary": "string",\n'
                '  "sections": {\n'
                '    "important_emerging_topics": [{"point": "string", "evidence_refs": ["string"]}],\n'
                '    "popular_designs": [{"point": "string", "evidence_refs": ["string"]}],\n'
                '    "customer_interests": [{"point": "string", "evidence_refs": ["string"]}],\n'
                '    "seasonal_opportunities": [{"point": "string", "evidence_refs": ["string"]}],\n'
                '    "content_opportunities": [{"point": "string", "evidence_refs": ["string"]}],\n'
                '    "product_development_ideas": [{"point": "string", "evidence_refs": ["string"]}]\n'
                "  },\n"
                '  "recommendations": [{"title": "string", "action": "string", "why_for_this_business": "string", "evidence_refs": ["string"]}]\n'
                "}"
            ),
        },
        {
            "role": "user",
            "content": json.dumps({"seed_topic": seed_topic, "business_context": context, "evidence": evidence}),
        },
    ]
    try:
        raw = ai_chat(prompt, temperature=0.3)
        if raw:
            m = re.search(r"\{.*\}", raw, re.DOTALL)
            if m:
                parsed = json.loads(m.group(0))
                if isinstance(parsed, dict) and "sections" in parsed:
                    return {"is_ai_generated": True, **parsed}
    except Exception as exc:
        logger.warning("trend_insights_ai_failed err=%s", exc.__class__.__name__)

    return {
        "is_ai_generated": True,
        "summary": f"Collected {len(articles)} web articles, {len(news)} news items, and {len(videos)} videos for {seed_topic}.",
        "sections": {},
        "recommendations": [],
    }


async def run_trend_intelligence(
    user_id: str,
    business_id: int,
    product_id: int | None,
    seed_topic: str = "",
    granularity: str = "weekly",
    range_days: int = 30,
    include_research: bool = True,
    include_topic_discovery: bool = True,
    include_youtube: bool = True,
    include_web_research: bool = True,
    include_ai_insights: bool = True,
) -> dict[str, Any]:
    ensure_tables()
    gran = "monthly" if granularity == "monthly" else "weekly"
    # The Overview already supplies a topic. Avoid the separate LLM discovery call on every filter change.
    if str(seed_topic or "").strip() and not include_topic_discovery:
        context = await asyncio.to_thread(load_business_context, business_id, product_id)
        seed = str(seed_topic).strip()
        subtopics = _fallback_subtopics(seed, context)
        discovery = {"seed_topic": seed, "context": context, "subtopics": subtopics}
    else:
        discovery = await asyncio.to_thread(discover_topics, user_id, business_id, product_id, seed_topic)
        seed = discovery["seed_topic"]
        context = discovery["context"]
        subtopics = discovery["subtopics"]
    geo = str(context.get("target_market") or context.get("business_locality") or "").strip()

    provider_errors: dict[str, str] = {}
    statuses = {s["provider"]: s for s in get_provider_statuses()}

    async def _run_tavily() -> dict[str, Any]:
        if not include_research or not include_web_research or not statuses["tavily"]["available"]:
            return {"articles": [], "news": []}
        ck = _cache_key(user_id, business_id, product_id, "tavily", {"seed": seed, "days": range_days})
        cached = _cache_get(ck)
        if cached:
            return cached
        try:
            res = await asyncio.to_thread(tavily_trend_provider.research, seed, context, range_days)
            _cache_set(user_id, business_id, product_id, "tavily", ck, res, CACHE_TTLS["tavily"])
            return res
        except SearchProviderError as exc:
            provider_errors["tavily"] = str(exc)
            return {"articles": [], "news": []}

    async def _run_youtube() -> dict[str, Any]:
        if not include_research or not include_youtube or not statuses["youtube"]["available"]:
            return {"most_viewed": [], "recent_relevant": [], "gaining_attention": []}
        ck = _cache_key(user_id, business_id, product_id, "youtube", {"seed": seed, "days": range_days})
        cached = _cache_get(ck)
        if cached:
            return cached
        try:
            # Only run viewCount search (100 quota units) - UI only displays most_viewed anyway
            mv = await asyncio.to_thread(
                youtube_provider.search_videos, 
                f"{seed} {context.get('product_category', '')}".strip(), 
                6, 
                "viewCount", 
                None
            )
            gaining = await asyncio.to_thread(_update_youtube_gaining, user_id, business_id, product_id, mv)
            res = {"most_viewed": mv, "recent_relevant": [], "gaining_attention": gaining}
            _cache_set(user_id, business_id, product_id, "youtube", ck, res, CACHE_TTLS["youtube"])
            return res
        except SearchProviderError as exc:
            # On 429 rate limit, return stale cache if available (even if expired)
            stale = _cache_get(ck, ignore_expiry=True)
            if stale:
                logger.info(f"YouTube 429 - returning stale cache for {seed}")
                return stale
            # Only show error if we have no data to return
            provider_errors["youtube"] = str(exc)
            return {"most_viewed": [], "recent_relevant": [], "gaining_attention": []}

    async def _run_serpapi() -> dict[str, Any]:
        geo_ctx = serpapi_provider.resolve_geo_context(context)
        topics_to_compare = [seed] + [t for t in subtopics if t.lower() != seed.lower()][:4]
        ck = _cache_key(
            user_id,
            business_id,
            product_id,
            "serpapi",
            {"topics": topics_to_compare, "days": range_days, "geo": geo_ctx["geo"]},
        )
        cached = _cache_get(ck)
        if cached:
            return cached

        if statuses["serpapi"]["available"]:
            try:
                res = await asyncio.to_thread(serpapi_provider.fetch_trends, topics_to_compare, context, range_days)
                _cache_set(user_id, business_id, product_id, "serpapi", ck, res, CACHE_TTLS["serpapi"])
                return res
            except SearchProviderError as exc:
                provider_errors["serpapi"] = str(exc)

        # SearchApi still runs when SerpApi is unconfigured, not only after a SerpApi error.
        if searchapi_provider.status().get("available"):
            try:
                fallback = await asyncio.to_thread(
                    _trends_from_searchapi,
                    topics_to_compare,
                    geo_ctx["geo"],
                    range_days,
                    geo_ctx["geography_scope"],
                )
                _cache_set(user_id, business_id, product_id, "serpapi", ck, fallback, CACHE_TTLS["serpapi"])
                return fallback
            except SearchProviderError as fallback_exc:
                provider_errors["searchapi"] = str(fallback_exc)

        stale = _cache_get(ck, ignore_expiry=True)
        if stale:
            return stale

        return {
            "geography_scope": geo_ctx["geography_scope"],
            "timeline": [],
            "related_queries": [],
            "related_topics": [],
            "regional_interest": [],
            "partial_errors": [],
        }

    tavily_res, youtube_res, serpapi_res = await asyncio.gather(_run_tavily(), _run_youtube(), _run_serpapi())
    geo_scope = serpapi_res.get("geography_scope") or serpapi_provider.resolve_geo_context(context)["geography_scope"]
    
    # Only surface partial_errors when data is actually missing; sub-call failures that still return data are logged but not blocking.
    if serpapi_res.get("partial_errors"):
        has_timeline = bool(serpapi_res.get("timeline"))
        has_queries = bool(serpapi_res.get("related_queries"))
        has_topics = bool(serpapi_res.get("related_topics"))
        if not (has_timeline or has_queries or has_topics):
            provider_errors["serpapi_partial"] = "; ".join(serpapi_res["partial_errors"])

    # Store only the requested API window; the graph should not be blank because a stale cache row won.
    # Historical rows remain available for explicit longer-range requests.
    # Always preserve original weekly observations in SQLite without overwriting earlier periods.
    obs_to_store = [
        {
            "related_topic": pt["topic"],
            "provider": "serpapi",
            "metric_type": "relative_interest_index",
            "metric_value": pt["value"],
            "metric_label": "Relative search interest index (0-100)",
            "period_start": pt["date"],
            "period_end": pt["date"],
            "metadata": {"raw_date_label": pt.get("raw_date_label", "")},
        }
        for pt in serpapi_res.get("timeline", [])
    ]
    await asyncio.to_thread(_store_observations, user_id, business_id, product_id, seed, obs_to_store, "weekly", geo_scope)

    series_rows = await asyncio.to_thread(_aggregate_series, user_id, business_id, product_id, seed, gran, range_days)
    serpapi_related = serpapi_res.get("related_queries", []) + serpapi_res.get("related_topics", [])
    related_topics, emerging_topics = _classify_related_topics(
        series_rows, serpapi_related, tavily_res.get("articles", [])
    )

    all_videos = youtube_res.get("most_viewed", []) + youtube_res.get("recent_relevant", [])
    ai_insights = (
        await asyncio.to_thread(
            _generate_consolidated_insights,
            seed,
            context,
            tavily_res.get("articles", []),
            tavily_res.get("news", []),
            all_videos,
            related_topics,
        )
        if include_ai_insights
        else {"is_ai_generated": False, "summary": "AI insights skipped for fast trend loading.", "sections": {}, "recommendations": []}
    )

    # Selective consolidated Hindsight learning (non-fatal, never raw results)
    if ai_insights.get("summary") and (tavily_res.get("articles") or all_videos or series_rows):
        try:
            await asyncio.to_thread(
                memory.retain_for_scope,
                business_id,
                product_id,
                f"Trend Intelligence ({seed}, {geo_scope}): {ai_insights['summary']}",
                user_id=user_id,
                context="trend_intelligence",
                tags=["trend-intelligence"],
            )
        except Exception as exc:
            logger.warning("trend_intel_hindsight_failed err=%s", exc.__class__.__name__)

    return {
        "seed_topic": seed,
        "suggested_topics": SUGGESTED_TOPICS,
        "subtopics": subtopics,
        "granularity": gran,
        "range_days": range_days,
        "geography_scope": geo_scope,
        "context": context,
        "provider_statuses": list(statuses.values()),
        "provider_errors": provider_errors,
        "time_series": series_rows,
        "related_topics": related_topics,
        "related_queries": serpapi_res.get("related_queries", []),
        "related_topics_breakdown": serpapi_res.get("related_topics", []),
        "regional_interest": serpapi_res.get("regional_interest", []),
        "emerging_topics": emerging_topics,
        "youtube": youtube_res,
        "tavily": tavily_res,
        "ai_insights": ai_insights,
        "last_refreshed": datetime.now(timezone.utc).isoformat(),
    }