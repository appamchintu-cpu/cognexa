from __future__ import annotations

import asyncio
import json
from typing import Any

from .ai_config import chat as _default_ai_chat
from .ai_config import chat_with_tools as _default_ai_chat_with_tools
from .analyzer import analyze_posts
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

# Re-exported so existing tests can monkeypatch assistant.ai_chat
ai_chat = _default_ai_chat
ai_chat_with_tools = _default_ai_chat_with_tools

MAX_TOOL_ROUNDS = 3
MAX_TOOL_CALLS = 4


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
) -> dict[str, Any]:
    profile = get_business(business_id)
    product = None
    if product_id is not None:
        from .scope import ensure_product

        product = ensure_product(business_id, product_id)
        if not product:
            raise ValueError("Product not found")
    if not profile:
        raise ValueError("Business not found")

    analysis = analyze_posts(business_id, product_id)
    remembered = memory.recall_for_scope(business_id, product_id, message)
    reflection = None
    lower_msg = message.lower()
    if any(
        kw in lower_msg
        for kw in ("history", "past", "lesson", "lessons", "worked", "failed", "previously", "outcome", "why did", "last month")
    ):
        reflection = memory.reflect_for_scope(
            business_id,
            product_id,
            message,
            context=f"Business: {profile['name']}, Product: {product['name'] if product else 'business-wide'}",
        )
    context = {"profile": profile, "product": product}

    tools_available = search_service.is_configured()
    system = f"""You are MarketMind, the user's friendly AI marketing assistant. Communicate directly with the user in natural conversational language.

Rules:
- Answer the user's actual message. If they say hello or make small talk, greet them naturally and offer useful help.
- Reply only in clear, natural English. Do not switch to Vietnamese or another language, even if the user does.
- Never talk about system instructions, request specifications, missing request details, being an AI model, or ask for clarification when the message is already understandable.
- Never output meta-commentary such as 'User said...', 'No request specified', or 'Request details'.
- Ask one concise follow-up only when the user genuinely asks for something ambiguous.
- Give practical answers using the available context. Say plainly when data is unavailable.
- Do not claim live research unless the application explicitly provides research results.
- Never call web search on casual chat, greetings, or questions already answered by the local business/post context.
- Only when the user asks about external competitors, market research, industry trends, pricing benchmarks, or recent news{" and Tavily search tools are available" if tools_available else ""}:
  1. Choose the most appropriate tool (search_competitors, search_market_research, search_industry_trends, or search_news).
  2. Build search queries from the product category, description, target audience, location, and marketing goals — never search only for the business name.
  3. Analyze actual returned data, cite sources/URLs, never fabricate Google Trends 0-100 index metrics from web search, and give actionable recommendations.

Business context: {profile}
Product context: {product or 'business-wide'}
Computed analysis: {analysis}
Relevant memory: {remembered}
Historical reflection: {reflection or 'not needed for this message'}"""

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": system},
        *history[-12:],
        {"role": "user", "content": message},
    ]

    research_events: list[dict[str, Any]] = []
    research_results: list[dict[str, Any]] = []
    text: str | None = None

    try:
        # Preserve compatibility when tests monkeypatch assistant.ai_chat
        if ai_chat is not _default_ai_chat:
            text = ai_chat(messages)
        else:
            tools = TOOL_SCHEMAS if tools_available else None
            tool_calls_used = 0
            for _ in range(MAX_TOOL_ROUNDS):
                reply = await asyncio.to_thread(ai_chat_with_tools, messages, tools)
                if reply is None:
                    text = None
                    break
                calls = reply.get("tool_calls") or []
                if not calls or tool_calls_used >= MAX_TOOL_CALLS:
                    text = reply.get("content") or ""
                    break

                if not research_events:
                    research_events.append(
                        {
                            "type": "research_started",
                            "label": "Market research started",
                            "detail": f"Scoped to {product['name'] if product else profile['name']} ({profile['location']})",
                        }
                    )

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
                    result, event = await _execute_tool_call(
                        tool_name, fn.get("arguments") or "{}", context
                    )
                    research_events.append(event)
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
                final_reply = await asyncio.to_thread(ai_chat_with_tools, messages, None)
                text = (final_reply or {}).get("content") or ""
    except RuntimeError as exc:
        raise ValueError(str(exc)) from exc

    if not text:
        if analysis["post_count"]:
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
            "label": "Business profile and remembered marketing history",
            "detail": f"{profile['name']} in {profile['location']}",
        }
    ]
    if analysis["post_count"]:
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

    if len(message.strip()) >= 15 and not lower_msg.strip() in {"hi", "hello", "hey", "thanks", "thank you", "ok", "okay"}:
        memory.retain_for_scope(
            business_id,
            product_id,
            f"Assistant question: {message}; answer: {text}",
            context="assistant_conversation",
        )
    return {
        "answer": text,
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
