from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from datetime import date, datetime, timedelta, timezone
from typing import Any, Awaitable, Callable

from .ai_config import chat as _default_ai_chat
from .ai_config import chat_with_tools as _default_ai_chat_with_tools
from .ai_config import sanitize_tool_markup
from .ai_config import get_config as get_ai_config
from .analyzer import analyze_posts
from .competitors import list_competitors
from .db import get_business
from .memory import memory
from .observability import (
    log_ai_execution,
    new_request_id,
    reset_request_context,
    set_request_context,
)
from .search_service import SearchProviderError, search_service
from .search_tools import (
    TOOL_SCHEMAS,
    search_competitors,
    search_industry_trends,
    search_market_research,
    search_news,
)
from .trends import get_trends

logger = logging.getLogger("marketmind.assistant")

# Re-exported so existing tests can monkeypatch assistant.ai_chat
ai_chat = _default_ai_chat
ai_chat_with_tools = _default_ai_chat_with_tools

MAX_TOOL_ROUNDS = 3
MAX_TOOL_CALLS = 4

_READ_CACHE: dict[tuple[Any, ...], tuple[float, Any]] = {}
_CACHE_TTL_S = 60.0

_TOOL_BY_NAME = {schema["function"]["name"]: schema for schema in TOOL_SCHEMAS}

_GREETING_RE = re.compile(
    r"^\s*(hi|hello|hey|good morning|good afternoon|good evening|thanks|thank you|ok|okay|yo|hola)[!.,\s]*$",
    re.IGNORECASE,
)


_COMPETITOR_TERMS = (
    "competitor", "competitors", "rival", "rivals", "other shop", "other brand",
    "benchmark", "pricing around", "competition",
)
_TREND_TERMS = (
    "trend", "trends", "trending", "news", "market research", "demand",
    "industry", "viral", "buzz",
)
_MEMORY_TERMS = (
    "memory", "memories", "remember", "remembered", "history", "past campaign",
    "previous campaign", "previous campaigns", "lesson", "lessons", "learned",
    "what worked", "worked in our", "failed", "previously", "outcome", "outcomes",
)
_ANALYTICS_TERMS = (
    "post", "posts", "likes", "comments", "shares", "reach", "impressions",
    "views", "engagement", "analytics", "stats", "statistics", "metrics", "data",
    "csv", "numbers", "report", "insights", "results", "summary", "format",
    "post type", "topic", "average", "avg", "best", "worst", "performance",
    "performed", "how many", "count", "compare", "last month", "this month",
    "last week", "this week", "past",
)


def classify_intent(message: str, history: list[dict[str, Any]] | None = None) -> str:
    text = (message or "").strip().lower()
    if not text or _GREETING_RE.match(text):
        current = "general"
    else:
        scores = {
            "competitors": sum(2 if " " in t else 1 for t in _COMPETITOR_TERMS if t in text),
            "trends": sum(2 if " " in t else 1 for t in _TREND_TERMS if t in text),
            "memory": sum(2 if " " in t else 1 for t in _MEMORY_TERMS if t in text),
            "social_analytics": sum(2 if " " in t else 1 for t in _ANALYTICS_TERMS if t in text),
        }

        # Competitor questions often include "latest" or "strategy"; keep them routed to competitors.
        if scores["competitors"] > 0:
            current = "competitors"
        else:
            best_intent = max(
                ("social_analytics", "memory", "trends"),
                key=lambda k: scores[k],
            )
            current = best_intent if scores[best_intent] > 0 else "general"

    if current == "general" and history:
        words = text.split()
        affirmations = {"yes", "yeah", "yep", "sure", "okay", "ok", "please", "do it", "go ahead"}
        short_follow_up = len(words) <= 6 or any(text == phrase or text.startswith(phrase + " ") for phrase in affirmations)
        if short_follow_up:
            for prior in reversed(history[-2:]):
                prior_text = prior.get("content", "") if isinstance(prior, dict) else ""
                if prior_text:
                    inherited = classify_intent(prior_text)
                    if inherited in {"competitors", "trends", "social_analytics", "memory"}:
                        return inherited
    return current


def _extract_date_range(message: str) -> tuple[str | None, str | None, str]:
    text = (message or "").lower()
    today = date.today()

    explicit = re.findall(r"\b(\d{4}-\d{2}-\d{2})\b", text)
    if len(explicit) >= 2:
        start_d, end_d = sorted(explicit[:2])
        return start_d, end_d, f"{start_d}..{end_d}"

    if "last month" in text:
        first_this = today.replace(day=1)
        last_prev = first_this - timedelta(days=1)
        first_prev = last_prev.replace(day=1)
        return first_prev.isoformat(), last_prev.isoformat(), "last_month"

    if "this month" in text:
        first_this = today.replace(day=1)
        return first_this.isoformat(), today.isoformat(), "this_month"

    if "last 7 days" in text or "last week" in text or "past week" in text:
        return (today - timedelta(days=7)).isoformat(), today.isoformat(), "last_7d"

    if "last 30 days" in text or "past 30 days" in text:
        return (today - timedelta(days=30)).isoformat(), today.isoformat(), "last_30d"

    return None, None, "all"


def _filter_posts_by_date(posts: list[dict[str, Any]], start_d: str | None, end_d: str | None) -> list[dict[str, Any]]:
    if not start_d and not end_d:
        return posts
    filtered = []
    for p in posts:
        d = str(p.get("date") or "")[:10]
        if not d:
            continue
        if start_d and d < start_d:
            continue
        if end_d and d > end_d:
            continue
        filtered.append(p)
    return filtered


def _compute_analysis_for_posts(posts: list[dict[str, Any]], product_id: int | None) -> dict[str, Any]:
    from collections import defaultdict
    from statistics import mean

    def _avgs(field: str) -> list[dict[str, Any]]:
        groups: dict[str, list[int]] = defaultdict(list)
        for p in posts:
            groups[str(p[field])].append(int(p["engagement"]))
        return sorted(
            [{"name": k, "average_engagement": round(mean(v), 2), "post_count": len(v)} for k, v in groups.items()],
            key=lambda item: item["average_engagement"],
            reverse=True,
        )

    by_type = _avgs("post_type")
    by_topic = _avgs("topic")
    avg = round(mean([int(p["engagement"]) for p in posts]), 2) if posts else 0
    best = max(posts, key=lambda p: p["engagement"]) if posts else None
    worst = min(posts, key=lambda p: p["engagement"]) if posts else None
    metrics_availability = {
        "likes": bool(posts),
        "comments": bool(posts),
        "shares": any(p.get("shares") is not None for p in posts),
        "reach": any(isinstance(p.get("reach"), (int, float)) and p.get("reach") > 0 for p in posts),
        "impressions": any(isinstance(p.get("impressions"), (int, float)) and p.get("impressions") > 0 for p in posts),
    }
    return {
        "product_id": product_id,
        "post_count": len(posts),
        "average_engagement": avg,
        "by_post_type": by_type,
        "by_topic": by_topic,
        "best_post": best,
        "worst_post": worst,
        "best_post_type": by_type[0] if by_type else None,
        "best_topic": by_topic[0] if by_topic else None,
        "total_likes": sum(int(p.get("likes") or 0) for p in posts),
        "total_comments": sum(int(p.get("comments") or 0) for p in posts),
        "total_shares": sum(int(p.get("shares") or 0) for p in posts if p.get("shares") is not None),
        "metrics_availability": metrics_availability,
        "summary": (
            "No posts in this date range."
            if not posts
            else f"{by_type[0]['name']} posts averaged {by_type[0]['average_engagement']} engagements, while {by_topic[0]['name']} averaged {by_topic[0]['average_engagement']}. Overall average: {avg}."
        ),
    }


def _cache_get(key: tuple[Any, ...]) -> Any | None:
    entry = _READ_CACHE.get(key)
    if not entry:
        return None
    ts, val = entry
    if time.monotonic() - ts > _CACHE_TTL_S:
        _READ_CACHE.pop(key, None)
        return None
    return val


def _cache_set(key: tuple[Any, ...], val: Any) -> Any:
    _READ_CACHE[key] = (time.monotonic(), val)
    return val


def clear_assistant_cache() -> None:
    _READ_CACHE.clear()


def _deterministic_analytics_answer(
    message: str,
    analysis: dict[str, Any],
    scope_label: str,
    date_label: str = "all",
    all_posts: list[dict[str, Any]] | None = None,
) -> str | None:
    text = message.lower()
    if any(kw in text for kw in ("why", "strategy", "plan", "suggest", "recommend", "idea", "write", "caption", "campaign", "lesson")):
        return None

    # Deterministic month-over-month comparison when requested
    if "compare" in text and "last month" in text and all_posts is not None:
        today = date.today()
        first_this = today.replace(day=1)
        last_prev = first_this - timedelta(days=1)
        first_prev = last_prev.replace(day=1)
        curr_posts = _filter_posts_by_date(all_posts, first_this.isoformat(), today.isoformat())
        prev_posts = _filter_posts_by_date(all_posts, first_prev.isoformat(), last_prev.isoformat())
        curr_a = _compute_analysis_for_posts(curr_posts, analysis.get("product_id"))
        prev_a = _compute_analysis_for_posts(prev_posts, analysis.get("product_id"))
        if not curr_a["post_count"] and not prev_a["post_count"]:
            return f"No posts are logged for {scope_label} in this month or last month."
        diff = round(curr_a["average_engagement"] - prev_a["average_engagement"], 2)
        direction = "up" if diff >= 0 else "down"
        return (
            f"For {scope_label}: this month has {curr_a['post_count']} post(s) averaging {curr_a['average_engagement']} engagement, "
            f"compared to last month's {prev_a['post_count']} post(s) averaging {prev_a['average_engagement']} ({direction} by {abs(diff)})."
        )

    if "compare" in text:
        return None

    period_suffix = f" ({date_label.replace('_', ' ')})" if date_label != "all" else ""
    if not analysis.get("post_count"):
        if any(kw in text for kw in (
            "how many posts", "post count", "total posts", "average engagement", "avg engagement",
            "best post", "best format", "best topic", "performed best", "best content",
            "likes", "comments", "shares",
        )):
            return f"No posts are logged{' for ' + date_label.replace('_', ' ') if date_label != 'all' else ''} for {scope_label}. Import a CSV or log posts in Social Analytics first."
        return None

    if any(kw in text for kw in ("how many posts", "post count", "total posts")):
        return f"{scope_label} has {analysis['post_count']} logged post(s){period_suffix} with an average engagement of {analysis['average_engagement']}."
    if "average engagement" in text or "avg engagement" in text:
        return f"The average engagement for {scope_label}{period_suffix} is {analysis['average_engagement']} across {analysis['post_count']} logged post(s)."
    if "shares" in text:
        avail = analysis.get("metrics_availability") or {}
        if not avail.get("shares"):
            return f"Share counts are not logged yet for {scope_label}{period_suffix}. Engagement is currently tracked via likes and comments."
        return f"{scope_label} logged {analysis.get('total_shares', 0)} total share(s) across {analysis['post_count']} post(s){period_suffix}."
    if "likes" in text and "comments" in text:
        return f"{scope_label}{period_suffix} recorded {analysis.get('total_likes', 0)} total likes and {analysis.get('total_comments', 0)} total comments across {analysis['post_count']} post(s)."
    if "likes" in text:
        return f"{scope_label}{period_suffix} recorded {analysis.get('total_likes', 0)} total likes across {analysis['post_count']} post(s)."
    if "comments" in text:
        return f"{scope_label}{period_suffix} recorded {analysis.get('total_comments', 0)} total comments across {analysis['post_count']} post(s)."
    if "best format" in text or "best post type" in text or "which format" in text:
        bt = analysis.get("best_post_type")
        if bt:
            return f"Your best format for {scope_label}{period_suffix} is {bt['name']}, averaging {bt['average_engagement']} engagements across {bt['post_count']} post(s)."
    if "best topic" in text:
        bt = analysis.get("best_topic")
        if bt:
            return f"Your best topic for {scope_label}{period_suffix} is '{bt['name']}', averaging {bt['average_engagement']} engagements across {bt['post_count']} post(s)."
    if "performed best" in text or "best content" in text or "best performing" in text or "top performing" in text:
        bf = analysis.get("best_post_type")
        bt = analysis.get("best_topic")
        bp = analysis.get("best_post")
        if bf and bt and bp:
            return (
                f"For {scope_label}{period_suffix}, {bf['name']} is your top format (avg {bf['average_engagement']}), "
                f"'{bt['name']}' is your top topic (avg {bt['average_engagement']}), and your highest post is "
                f"'{bp['topic']}' ({bp['post_type']}, {bp['date']}) with {bp['engagement']} engagements."
            )
    if "best post" in text or "top post" in text:
        bp = analysis.get("best_post")
        if bp:
            return f"Your best post for {scope_label}{period_suffix} is '{bp['topic']}' ({bp['post_type']}, {bp['date']}) with {bp['engagement']} engagements ({bp['likes']} likes, {bp['comments']} comments)."
    return None


def _tools_for_intent(intent: str, tools_available: bool) -> list[dict[str, Any]] | None:
    if not tools_available:
        return None
    if intent == "competitors":
        return [_TOOL_BY_NAME["search_competitors"], _TOOL_BY_NAME["search_market_research"]]
    if intent == "trends":
        return [_TOOL_BY_NAME["search_industry_trends"], _TOOL_BY_NAME["search_news"]]
    return None


async def _execute_tool_call(
    name: str,
    raw_arguments: str | dict[str, Any],
    context: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    if isinstance(raw_arguments, str):
        try:
            args = json.loads(raw_arguments or "{}")
        except json.JSONDecodeError:
            args = {}
    elif isinstance(raw_arguments, dict):
        args = raw_arguments
    else:
        args = {}

    query_display = ""
    api_label = "Tavily"
    try:
        if name == "search_competitors":
            api_label = "Tavily (competitors)"
            query_display = str(args.get("query") or "").strip()
            result = await search_competitors(
                query=query_display,
                location=str(args.get("location") or ""),
                context=context,
            )
            count = len(result.get("results") or [])
            status = "empty" if count == 0 else "completed"
            summary = f"Collected {count} competitor result(s)."
        elif name == "search_market_research":
            api_label = "Tavily (market research)"
            query_display = str(args.get("query") or "").strip()
            result = await search_market_research(query=query_display, context=context)
            count = len(result.get("results") or [])
            status = "empty" if count == 0 else "completed"
            summary = f"Collected {count} market research result(s)."
        elif name == "search_industry_trends":
            api_label = "Tavily (industry trends)"
            query_display = str(args.get("query") or "").strip()
            result = await search_industry_trends(query=query_display, context=context)
            count = len(result.get("results") or [])
            status = "empty" if count == 0 else "completed"
            summary = f"Collected {count} industry trend result(s)."
        elif name == "search_news":
            api_label = "Tavily (news)"
            query_display = str(args.get("query") or "").strip()
            days = int(args.get("days") or 7)
            result = await search_news(query=query_display, days=days, context=context)
            count = len(result.get("results") or [])
            status = "empty" if count == 0 else "completed"
            summary = f"Collected {count} news result(s)."
        else:
            result = {"error": f"Unknown tool: {name}"}
            status = "error"
            summary = f"Unsupported tool '{name}'."
    except SearchProviderError as exc:
        result = {"error": str(exc), "code": exc.code}
        status = "error"
        summary = str(exc)

    event = {
        "type": "tool_call",
        "tool": name,
        "api": api_label,
        "query": query_display,
        "status": status,
        "summary": summary,
        "source_url": result.get("source_url") or "",
    }
    return result, event


async def answer_async(
    business_id: int,
    product_id: int | None,
    message: str,
    history: list[dict[str, str]],
    on_progress: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
    user_id: str = "default",
) -> dict[str, Any]:
    request_id = new_request_id()
    ctx_tokens = set_request_context(request_id, user_id)
    started_at = datetime.now(timezone.utc).isoformat()
    t_total_start = time.perf_counter()
    timings: dict[str, float] = {
        "cache_lookup_ms": 0.0,
        "intent_ms": 0.0,
        "sql_ms": 0.0,
        "hindsight_ms": 0.0,
        "hindsight_recall_ms": 0.0,
        "hindsight_reflect_ms": 0.0,
        "search_ms": 0.0,
        "llm_ms": 0.0,
        "response_gen_ms": 0.0,
        "total_ms": 0.0,
    }
    sql_categories: list[str] = []
    hindsight_recall_status = "skipped"
    hindsight_reflect_status = "skipped"
    tavily_status = "skipped"
    cache_hit = False
    llm_call_count = 0
    tool_calls_log: list[dict[str, str]] = []
    exec_status = "success"
    error_category = ""
    intent = "general"

    ai_cfg = get_ai_config()
    llm_provider = str(ai_cfg.get("provider") or "")
    llm_model = str(ai_cfg.get("model") or "")

    async def emit(payload: dict[str, Any]) -> None:
        if on_progress:
            await on_progress(payload)

    try:
        t_sql = time.perf_counter()
        profile = get_business(business_id)
        sql_categories.append("business_profile")
        product = None
        if product_id is not None:
            from .scope import ensure_product

            product = ensure_product(business_id, product_id)
            sql_categories.append("product_scope")
            if not product:
                raise ValueError("Product not found")
        if not profile:
            raise ValueError("Business not found")
        timings["sql_ms"] += (time.perf_counter() - t_sql) * 1000

        t_intent = time.perf_counter()
        intent = classify_intent(message, history)
        timings["intent_ms"] = (time.perf_counter() - t_intent) * 1000
        scope_label = product["name"] if product else profile["name"]
        await emit({"type": "progress", "stage": "intent", "request_id": request_id, "label": f"Intent: {intent.replace('_', ' ')}"})

        analysis: dict[str, Any] = {"post_count": 0, "summary": ""}
        all_posts_for_compare: list[dict[str, Any]] | None = None
        competitors_ctx: list[dict[str, Any]] = []
        trends_ctx: list[dict[str, Any]] = []
        remembered: Any = None
        reflection: Any = None
        start_d, end_d, date_label = _extract_date_range(message)

        if intent == "social_analytics":
            await emit({"type": "progress", "stage": "context", "request_id": request_id, "label": "Loading social analytics..."})
            norm_q = " ".join(message.lower().split())
            resp_cache_key = ("assistant_resp", user_id, business_id, product_id, date_label, norm_q)
            t_cache = time.perf_counter()
            cached_resp = _cache_get(resp_cache_key) if ai_chat is _default_ai_chat else None
            timings["cache_lookup_ms"] += (time.perf_counter() - t_cache) * 1000
            if cached_resp is not None:
                cache_hit = True
                timings["total_ms"] = round((time.perf_counter() - t_total_start) * 1000, 2)
                timings["cache_lookup_ms"] = round(timings["cache_lookup_ms"], 2)
                return {**cached_resp, "request_id": request_id, "timings": {k: round(v, 2) for k, v in timings.items()}}

            t_cache = time.perf_counter()
            analysis_cache_key = ("analysis", user_id, business_id, product_id, date_label)
            cached = _cache_get(analysis_cache_key)
            timings["cache_lookup_ms"] += (time.perf_counter() - t_cache) * 1000

            t_sql = time.perf_counter()
            sql_categories.append("social_analytics")
            if cached is not None:
                analysis = cached
                cache_hit = True
            else:
                if start_d or end_d:
                    from .posts import list_posts

                    raw_posts = list_posts(business_id, product_id)
                    all_posts_for_compare = raw_posts
                    filtered = _filter_posts_by_date(raw_posts, start_d, end_d)
                    analysis = _cache_set(analysis_cache_key, _compute_analysis_for_posts(filtered, product_id))
                else:
                    raw_analysis = analyze_posts(business_id, product_id, include_ai=False)
                    # Enrich with total likes/comments/shares for deterministic queries
                    from .posts import list_posts

                    raw_posts = list_posts(business_id, product_id)
                    raw_analysis["total_likes"] = sum(int(p.get("likes") or 0) for p in raw_posts)
                    raw_analysis["total_comments"] = sum(int(p.get("comments") or 0) for p in raw_posts)
                    raw_analysis["total_shares"] = sum(int(p.get("shares") or 0) for p in raw_posts if p.get("shares") is not None)
                    analysis = _cache_set(analysis_cache_key, raw_analysis)
            if "compare" in message.lower() and all_posts_for_compare is None:
                from .posts import list_posts

                all_posts_for_compare = list_posts(business_id, product_id)
            timings["sql_ms"] += (time.perf_counter() - t_sql) * 1000
        elif intent == "general" and not _GREETING_RE.match((message or "").strip()):
            # Casual analytics questions still need imported post context. Keep this
            # lightweight and skip it for greetings, which should remain cheap.
            t_sql = time.perf_counter()
            sql_categories.append("social_analytics")
            analysis = analyze_posts(business_id, product_id, include_ai=False)
            timings["sql_ms"] += (time.perf_counter() - t_sql) * 1000
        elif intent == "competitors":
            await emit({"type": "progress", "stage": "context", "request_id": request_id, "label": "Loading competitor records..."})
            t_sql = time.perf_counter()
            sql_categories.append("competitors")
            competitors_ctx = [
                {"name": c.get("name"), "location": c.get("location"), "price_range": c.get("price_range"), "topics": c.get("topics")}
                for c in list_competitors(business_id, product_id)[:8]
            ]
            timings["sql_ms"] += (time.perf_counter() - t_sql) * 1000
            t_mem = time.perf_counter()
            try:
                remembered = await asyncio.to_thread(
                    memory.recall_for_scope, business_id, product_id, message, user_id=user_id, budget="low"
                )
                hindsight_recall_status = "success"
            except Exception as exc:
                hindsight_recall_status = "error"
                logger.warning("hindsight_recall_error request_id=%s err=%s", request_id, exc.__class__.__name__)
            dt_mem = (time.perf_counter() - t_mem) * 1000
            timings["hindsight_recall_ms"] += dt_mem
            timings["hindsight_ms"] += dt_mem
        elif intent == "trends":
            await emit({"type": "progress", "stage": "context", "request_id": request_id, "label": "Loading trend observations..."})
            t_sql = time.perf_counter()
            sql_categories.append("trends")
            trends_ctx = [
                {"topic": t.get("topic") or t.get("title"), "value": t.get("value"), "date": t.get("observation_date") or t.get("source_date")}
                for t in get_trends(business_id, product_id)[:8]
            ]
            timings["sql_ms"] += (time.perf_counter() - t_sql) * 1000
            t_mem = time.perf_counter()
            try:
                remembered = await asyncio.to_thread(
                    memory.recall_for_scope, business_id, product_id, message, user_id=user_id, budget="low"
                )
                hindsight_recall_status = "success"
            except Exception as exc:
                hindsight_recall_status = "error"
                logger.warning("hindsight_recall_error request_id=%s err=%s", request_id, exc.__class__.__name__)
            dt_mem = (time.perf_counter() - t_mem) * 1000
            timings["hindsight_recall_ms"] += dt_mem
            timings["hindsight_ms"] += dt_mem
        elif intent == "memory":
            await emit({"type": "progress", "stage": "context", "request_id": request_id, "label": "Recalling business memory..."})
            t_rec = time.perf_counter()
            try:
                remembered = await asyncio.to_thread(
                    memory.recall_for_scope, business_id, product_id, message, user_id=user_id, budget="low"
                )
                hindsight_recall_status = "success"
            except Exception as exc:
                hindsight_recall_status = "error"
                logger.warning("hindsight_recall_error request_id=%s err=%s", request_id, exc.__class__.__name__)
            dt_rec = (time.perf_counter() - t_rec) * 1000
            timings["hindsight_recall_ms"] += dt_rec
            timings["hindsight_ms"] += dt_rec

            if any(kw in message.lower() for kw in ("lesson", "learned", "worked", "failed", "outcome", "summarize", "summary", "why")):
                t_ref = time.perf_counter()
                try:
                    reflection = await asyncio.to_thread(
                        memory.reflect_for_scope,
                        business_id,
                        product_id,
                        message,
                        user_id=user_id,
                        context=f"Business: {profile['name']}, Product: {scope_label}",
                    )
                    hindsight_reflect_status = "success"
                except Exception as exc:
                    hindsight_reflect_status = "error"
                    logger.warning("hindsight_reflect_error request_id=%s err=%s", request_id, exc.__class__.__name__)
                dt_ref = (time.perf_counter() - t_ref) * 1000
                timings["hindsight_reflect_ms"] += dt_ref
                timings["hindsight_ms"] += dt_ref

        if intent == "social_analytics" and ai_chat is _default_ai_chat:
            t_gen = time.perf_counter()
            fast_answer = _deterministic_analytics_answer(
                message, analysis, scope_label, date_label=date_label, all_posts=all_posts_for_compare
            )
            if fast_answer:
                timings["response_gen_ms"] = (time.perf_counter() - t_gen) * 1000
                timings["total_ms"] = (time.perf_counter() - t_total_start) * 1000
                timings = {k: round(v, 2) for k, v in timings.items()}
                logger.info("assistant_fast_path request_id=%s intent=%s timings=%s", request_id, intent, timings)
                fast_payload = {
                    "request_id": request_id,
                    "answer": fast_answer,
                    "intent": intent,
                    "timings": timings,
                    "used": [{"type": "memory", "label": "Computed analytics (fast-path)", "detail": analysis["summary"]}],
                    "research_events": [],
                    "research_results": [],
                }
                norm_q = " ".join(message.lower().split())
                _cache_set(("assistant_resp", user_id, business_id, product_id, date_label, norm_q), fast_payload)
                return fast_payload

        if intent == "social_analytics" and remembered is None and any(
            kw in message.lower() for kw in ("why", "history", "past", "previous", "lesson", "worked", "failed", "campaign")
        ):
            t_mem = time.perf_counter()
            try:
                remembered = await asyncio.to_thread(
                    memory.recall_for_scope, business_id, product_id, message, user_id=user_id, budget="low"
                )
                hindsight_recall_status = "success"
            except Exception as exc:
                hindsight_recall_status = "error"
                logger.warning("hindsight_recall_error request_id=%s err=%s", request_id, exc.__class__.__name__)
            dt_mem = (time.perf_counter() - t_mem) * 1000
            timings["hindsight_recall_ms"] += dt_mem
            timings["hindsight_ms"] += dt_mem

        compact_profile = {
            "name": profile.get("name"),
            "category": profile.get("category"),
            "location": profile.get("location"),
            "audience": profile.get("audience"),
            "goal": profile.get("goal"),
        }
        compact_product = (
            {
                "name": product.get("name"),
                "category": product.get("category"),
                "target_audience": product.get("target_audience"),
                "target_geography": product.get("target_geography"),
            }
            if product
            else "business-wide"
        )

        context_parts = [
            f"Business: {json.dumps(compact_profile)}",
            f"Product: {json.dumps(compact_product) if isinstance(compact_product, dict) else compact_product}",
        ]
        if analysis.get("post_count", 0) > 0:
            compact_analysis = {
                "post_count": analysis.get("post_count"),
                "average_engagement": analysis.get("average_engagement"),
                "by_post_type": analysis.get("by_post_type", [])[:5],
                "top_topics": analysis.get("by_topic", [])[:5],
                "best_post": analysis.get("best_post"),
                "worst_post": analysis.get("worst_post"),
            }
            context_parts.append(f"Social analytics: {json.dumps(compact_analysis, default=str)}")
        if competitors_ctx:
            context_parts.append(f"Saved competitors: {json.dumps(competitors_ctx)}")
        if trends_ctx:
            context_parts.append(f"Saved trends: {json.dumps(trends_ctx)}")
        if remembered:
            context_parts.append(f"Relevant memory: {json.dumps(remembered, default=str)}")
        if reflection:
            context_parts.append(f"Historical reflection: {json.dumps(reflection, default=str)}")

        context = {"profile": profile, "product": product}
        tools_available = search_service.is_configured()
        tools = _tools_for_intent(intent, tools_available)

        system = (
            "You are Cognexa, the user's friendly AI marketing assistant. If asked who you are, say you are Cognexa. Reply concisely and only in clear, natural English.\n"
            "Rules:\n"
            "- Never output meta-commentary, internal reasoning, or plans.\n"
            "- If they say hello, greet them warmly and ask what they need.\n"
            "- Answer directly using only the provided context or tool results.\n"
            "- Never fabricate numbers, Google Trends scores, or unverified sources.\n"
            "- Never call web search on casual chat or when local context already answers the question.\n\n"
            + "\n".join(context_parts)
        )

        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system},
            *history[-8:],
            {"role": "user", "content": message},
        ]

        research_events: list[dict[str, Any]] = []
        research_results: list[dict[str, Any]] = []
        text: str | None = None

        try:
            if ai_chat is not _default_ai_chat:
                await emit({"type": "progress", "stage": "llm", "request_id": request_id, "label": "Generating response..."})
                t_llm = time.perf_counter()
                llm_call_count += 1
                text = ai_chat(messages)
                timings["llm_ms"] += (time.perf_counter() - t_llm) * 1000
            else:
                tool_calls_used = 0
                for _ in range(MAX_TOOL_ROUNDS):
                    await emit({"type": "progress", "stage": "llm", "request_id": request_id, "label": "Thinking..."})
                    t_llm = time.perf_counter()
                    llm_call_count += 1
                    reply = await asyncio.to_thread(ai_chat_with_tools, messages, tools)
                    timings["llm_ms"] += (time.perf_counter() - t_llm) * 1000
                    if reply is None:
                        text = None
                        break
                    calls = reply.get("tool_calls") or []
                    if not calls or tool_calls_used >= MAX_TOOL_CALLS:
                        text = reply.get("content") or ""
                        break

                    if not research_events:
                        start_ev = {
                            "type": "research_started",
                            "label": "Market research started",
                            "detail": f"Scoped to {scope_label} ({profile['location']})",
                        }
                        research_events.append(start_ev)
                        await emit(start_ev)

                    messages.append(
                        {
                            "role": "assistant",
                            "content": reply.get("content") or "",
                            "tool_calls": calls[: MAX_TOOL_CALLS - tool_calls_used],
                        }
                    )
                    for call in calls[: MAX_TOOL_CALLS - tool_calls_used]:
                        tool_calls_used += 1
                        fn = call.get("function") or {}
                        tool_name = fn.get("name") or ""
                        await emit({"type": "progress", "stage": "tool", "request_id": request_id, "label": f"Searching via {tool_name}..."})
                        t_search = time.perf_counter()
                        result, event = await _execute_tool_call(
                            tool_name, fn.get("arguments") or "{}", context
                        )
                        timings["search_ms"] += (time.perf_counter() - t_search) * 1000
                        tool_calls_log.append({"tool": tool_name, "status": str(event.get("status") or "")})
                        tavily_status = "error" if event.get("status") == "error" else "success"
                        research_events.append(event)
                        await emit(event)
                        if not result.get("error"):
                            research_results.append({**result, "api": event["api"]})
                        messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": call.get("id") or f"call_{tool_calls_used}",
                                "content": json.dumps(result),
                            }
                        )
                    if tool_calls_used >= MAX_TOOL_CALLS:
                        tools = None
                else:
                    t_llm = time.perf_counter()
                    llm_call_count += 1
                    final_reply = await asyncio.to_thread(ai_chat_with_tools, messages, None)
                    timings["llm_ms"] += (time.perf_counter() - t_llm) * 1000
                    text = (final_reply or {}).get("content") or ""
        except RuntimeError as exc:
            raise ValueError(str(exc)) from exc

        t_gen = time.perf_counter()
        text = sanitize_tool_markup(text)
        if not text:
            if intent == "general":
                text = f"Hi! I'm Cognexa for {scope_label}. Ask me about your social analytics, competitors, or market trends."
            elif analysis.get("post_count"):
                best_type = analysis["best_post_type"]["name"]
                best_topic = analysis["best_topic"]["name"]
                text = (
                    f"This weekend, publish a {best_type} about {best_topic}. "
                    f"It is your strongest recorded pattern, so connect it to a clear visit or order call to action for {profile['location']}."
                )
            else:
                text = (
                    f"Start with a friendly local {profile['brand_tone']} post about {profile['products']} "
                    f"for {profile['audience']} in {profile['location']}. Log the result so I can improve the next recommendation."
                )

        used = [
            {
                "type": "memory",
                "label": "Business profile",
                "detail": f"{profile['name']} in {profile['location']} (intent: {intent})",
            }
        ]
        if analysis.get("post_count"):
            used.append(
                {
                    "type": "memory",
                    "label": "Computed performance analysis",
                    "detail": analysis["summary"],
                }
            )
        for event in research_events:
            if event.get("type") == "tool_call":
                used.append(
                    {
                        "type": "tool",
                        "label": f"{event['tool']} · {event['api']}",
                        "detail": f"{event['query']} — {event['summary']}",
                    }
                )

        if intent != "general" and len(message.strip()) >= 15:
            try:
                memory.retain_for_scope(
                    business_id,
                    product_id,
                    f"Assistant question: {message}; answer: {text}",
                    user_id=user_id,
                    context="assistant_conversation",
                )
            except Exception as exc:
                logger.warning("hindsight_retain_error request_id=%s err=%s", request_id, exc.__class__.__name__)

        timings["response_gen_ms"] = (time.perf_counter() - t_gen) * 1000
        timings["total_ms"] = (time.perf_counter() - t_total_start) * 1000
        timings = {k: round(v, 2) for k, v in timings.items()}
        logger.info("assistant_request request_id=%s intent=%s timings=%s", request_id, intent, timings)

        return {
            "request_id": request_id,
            "answer": text,
            "intent": intent,
            "timings": timings,
            "used": used,
            "research_events": research_events,
            "research_results": research_results,
        }
    except Exception as exc:
        exec_status = "failed"
        error_category = exc.__class__.__name__
        raise
    finally:
        timings["total_ms"] = round((time.perf_counter() - t_total_start) * 1000, 2)
        log_ai_execution(
            {
                "request_id": request_id,
                "user_id": user_id,
                "business_id": business_id,
                "product_id": product_id,
                "intent": intent,
                "started_at": started_at,
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "total_ms": timings["total_ms"],
                "cache_lookup_ms": timings["cache_lookup_ms"],
                "intent_ms": timings["intent_ms"],
                "sql_ms": timings["sql_ms"],
                "hindsight_recall_ms": timings["hindsight_recall_ms"],
                "hindsight_reflect_ms": timings["hindsight_reflect_ms"],
                "search_ms": timings["search_ms"],
                "llm_ms": timings["llm_ms"],
                "response_gen_ms": timings["response_gen_ms"],
                "llm_provider": llm_provider,
                "llm_model": llm_model,
                "llm_call_count": llm_call_count,
                "tool_calls": tool_calls_log,
                "sql_categories": sql_categories,
                "hindsight_recall_status": hindsight_recall_status,
                "hindsight_reflect_status": hindsight_reflect_status,
                "tavily_status": tavily_status,
                "cache_hit": cache_hit,
                "status": exec_status,
                "error_category": error_category,
            }
        )
        reset_request_context(ctx_tokens)


def answer(
    business_id: int,
    product_id: int | None,
    message: str,
    history: list[dict[str, str]],
    user_id: str = "default",
) -> dict[str, Any]:
    return asyncio.run(answer_async(business_id, product_id, message, history, user_id=user_id))
