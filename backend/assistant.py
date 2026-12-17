from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from typing import Any, Awaitable, Callable

from .ai_config import chat as _default_ai_chat
from .ai_config import chat_with_tools as _default_ai_chat_with_tools
from .analyzer import analyze_posts
from .competitors import list_competitors
from .db import get_business
from .memory import memory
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


def classify_intent(message: str) -> str:
    text = (message or "").strip().lower()
    if not text or _GREETING_RE.match(text):
        return "general"
    if any(kw in text for kw in ("competitor", "rival", "other shop", "other brand", "benchmark", "pricing around")):
        return "competitors"
    if any(kw in text for kw in ("trend", "trending", "news", "market research", "demand", "industry", "latest")):
        return "trends"
    if any(kw in text for kw in ("memory", "remember", "history", "past", "lesson", "worked", "failed", "previously", "last month")):
        return "memory"
    if any(kw in text for kw in ("post", "likes", "comments", "shares", "reach", "impressions", "engagement", "analytics", "format", "topic", "average", "best", "worst", "performance")):
        return "social_analytics"
    return "general"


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


def _deterministic_analytics_answer(message: str, analysis: dict[str, Any], scope_label: str) -> str | None:
    text = message.lower()
    if any(kw in text for kw in ("why", "strategy", "plan", "suggest", "recommend", "idea", "write", "caption", "campaign", "compare")):
        return None
    if not analysis.get("post_count"):
        if any(kw in text for kw in ("how many posts", "post count", "average engagement", "best post", "best format", "best topic")):
            return f"No posts are logged yet for {scope_label}. Import a CSV or log posts in Social Analytics first."
        return None
    if any(kw in text for kw in ("how many posts", "post count", "total posts")):
        return f"{scope_label} has {analysis['post_count']} logged post(s) with an average engagement of {analysis['average_engagement']}."
    if "average engagement" in text or "avg engagement" in text:
        return f"The average engagement for {scope_label} is {analysis['average_engagement']} across {analysis['post_count']} logged post(s)."
    if "best format" in text or "best post type" in text:
        bt = analysis.get("best_post_type")
        if bt:
            return f"Your best format for {scope_label} is {bt['name']}, averaging {bt['average_engagement']} engagements across {bt['post_count']} post(s)."
    if "best topic" in text:
        bt = analysis.get("best_topic")
        if bt:
            return f"Your best topic for {scope_label} is '{bt['name']}', averaging {bt['average_engagement']} engagements across {bt['post_count']} post(s)."
    if "best post" in text:
        bp = analysis.get("best_post")
        if bp:
            return f"Your best post for {scope_label} is '{bp['topic']}' ({bp['post_type']}, {bp['date']}) with {bp['engagement']} engagements ({bp['likes']} likes, {bp['comments']} comments)."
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
) -> dict[str, Any]:
    t_total_start = time.perf_counter()
    timings: dict[str, float] = {"sql_ms": 0.0, "hindsight_ms": 0.0, "search_ms": 0.0, "llm_ms": 0.0, "total_ms": 0.0}

    async def emit(payload: dict[str, Any]) -> None:
        if on_progress:
            await on_progress(payload)

    t_sql = time.perf_counter()
    profile = get_business(business_id)
    product = None
    if product_id is not None:
        from .scope import ensure_product

        product = ensure_product(business_id, product_id)
        if not product:
            raise ValueError("Product not found")
    if not profile:
        raise ValueError("Business not found")
    timings["sql_ms"] += (time.perf_counter() - t_sql) * 1000

    intent = classify_intent(message)
    scope_label = product["name"] if product else profile["name"]
    await emit({"type": "progress", "stage": "intent", "label": f"Intent: {intent.replace('_', ' ')}"})

    analysis: dict[str, Any] = {"post_count": 0, "summary": ""}
    competitors_ctx: list[dict[str, Any]] = []
    trends_ctx: list[dict[str, Any]] = []
    remembered: Any = None
    reflection: Any = None

    if intent == "social_analytics":
        await emit({"type": "progress", "stage": "context", "label": "Loading social analytics..."})
        t_sql = time.perf_counter()
        cache_key = ("analysis", business_id, product_id)
        cached = _cache_get(cache_key)
        if cached is not None:
            analysis = cached
        else:
            analysis = _cache_set(cache_key, analyze_posts(business_id, product_id, include_ai=False))
        timings["sql_ms"] += (time.perf_counter() - t_sql) * 1000
    elif intent == "competitors":
        await emit({"type": "progress", "stage": "context", "label": "Loading competitor records..."})
        t_sql = time.perf_counter()
        competitors_ctx = [
            {"name": c.get("name"), "location": c.get("location"), "price_range": c.get("price_range"), "topics": c.get("topics")}
            for c in list_competitors(business_id, product_id)[:8]
        ]
        timings["sql_ms"] += (time.perf_counter() - t_sql) * 1000
        t_mem = time.perf_counter()
        remembered = memory.recall_for_scope(business_id, product_id, message)
        timings["hindsight_ms"] += (time.perf_counter() - t_mem) * 1000
    elif intent == "trends":
        await emit({"type": "progress", "stage": "context", "label": "Loading trend observations..."})
        t_sql = time.perf_counter()
        trends_ctx = [
            {"topic": t.get("topic") or t.get("title"), "value": t.get("value"), "date": t.get("observation_date") or t.get("source_date")}
            for t in get_trends(business_id, product_id)[:8]
        ]
        timings["sql_ms"] += (time.perf_counter() - t_sql) * 1000
        t_mem = time.perf_counter()
        remembered = memory.recall_for_scope(business_id, product_id, message)
        timings["hindsight_ms"] += (time.perf_counter() - t_mem) * 1000
    elif intent == "memory":
        await emit({"type": "progress", "stage": "context", "label": "Recalling business memory..."})
        t_mem = time.perf_counter()
        remembered = memory.recall_for_scope(business_id, product_id, message)
        if any(kw in message.lower() for kw in ("history", "past", "lesson", "worked", "failed", "previously", "outcome", "last month")):
            reflection = memory.reflect_for_scope(
                business_id,
                product_id,
                message,
                context=f"Business: {profile['name']}, Product: {scope_label}",
            )
        timings["hindsight_ms"] += (time.perf_counter() - t_mem) * 1000

    if intent == "social_analytics" and ai_chat is _default_ai_chat:
        fast_answer = _deterministic_analytics_answer(message, analysis, scope_label)
        if fast_answer:
            timings["total_ms"] = (time.perf_counter() - t_total_start) * 1000
            timings = {k: round(v, 2) for k, v in timings.items()}
            logger.info("assistant_fast_path intent=%s timings=%s", intent, timings)
            return {
                "answer": fast_answer,
                "intent": intent,
                "timings": timings,
                "used": [{"type": "memory", "label": "Computed analytics (fast-path)", "detail": analysis["summary"]}],
                "research_events": [],
                "research_results": [],
            }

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
    if intent == "social_analytics":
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
        "You are MarketMind, the user's friendly AI marketing assistant. Reply concisely and only in clear, natural English.\n"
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
            await emit({"type": "progress", "stage": "llm", "label": "Generating response..."})
            t_llm = time.perf_counter()
            text = ai_chat(messages)
            timings["llm_ms"] += (time.perf_counter() - t_llm) * 1000
        else:
            tool_calls_used = 0
            for _ in range(MAX_TOOL_ROUNDS):
                await emit({"type": "progress", "stage": "llm", "label": "Thinking..."})
                t_llm = time.perf_counter()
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
                    await emit({"type": "progress", "stage": "tool", "label": f"Searching via {tool_name}..."})
                    t_search = time.perf_counter()
                    result, event = await _execute_tool_call(
                        tool_name, fn.get("arguments") or "{}", context
                    )
                    timings["search_ms"] += (time.perf_counter() - t_search) * 1000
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
                final_reply = await asyncio.to_thread(ai_chat_with_tools, messages, None)
                timings["llm_ms"] += (time.perf_counter() - t_llm) * 1000
                text = (final_reply or {}).get("content") or ""
    except RuntimeError as exc:
        raise ValueError(str(exc)) from exc

    if not text:
        if intent == "general":
            text = f"Hi! I'm MarketMind for {scope_label}. Ask me about your social analytics, competitors, or market trends."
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
        memory.retain_for_scope(
            business_id,
            product_id,
            f"Assistant question: {message}; answer: {text}",
            context="assistant_conversation",
        )

    timings["total_ms"] = (time.perf_counter() - t_total_start) * 1000
    timings = {k: round(v, 2) for k, v in timings.items()}
    logger.info("assistant_request intent=%s timings=%s", intent, timings)

    return {
        "answer": text,
        "intent": intent,
        "timings": timings,
        "used": used,
        "research_events": research_events,
        "research_results": research_results,
    }


def answer(
    business_id: int,
    product_id: int | None,
    message: str,
    history: list[dict[str, str]],
) -> dict[str, Any]:
    return asyncio.run(answer_async(business_id, product_id, message, history))
