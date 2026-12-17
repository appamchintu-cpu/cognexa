from __future__ import annotations

import asyncio
from typing import Any

from .search_service import SearchProviderError, search_service

TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "search_competitors",
            "description": (
                "Search the web via Tavily for real competitors, pricing benchmarks, and local/category alternatives "
                "relevant to the active business and product."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Competitor search query (e.g. 'custom birthday cakes' or 'bridal embroidery boutique').",
                    },
                    "location": {
                        "type": "string",
                        "description": "Optional city/region/country for localized competitor discovery.",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_market_research",
            "description": (
                "Search the web via Tavily for market research, customer preferences, pricing benchmarks, and "
                "marketing strategies tailored to the active product and audience."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Market research question or topic.",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_industry_trends",
            "description": (
                "Search the web via Tavily for current industry trends, seasonal demand shifts, and emerging "
                "content formats in the product's category."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Industry or category trend query.",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_news",
            "description": (
                "Search recent news via Tavily for timely market events, consumer news, or industry announcements."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "News search query.",
                    },
                    "days": {
                        "type": "integer",
                        "description": "Lookback window in days (1-30, default 7).",
                    },
                },
                "required": ["query"],
            },
        },
    },
]


def _build_scoped_query(query: str, context: dict[str, Any] | None = None, location: str = "", suffix: str = "") -> str:
    clean = (query or "").strip()
    if not clean:
        raise SearchProviderError("Search query cannot be empty.", 400, "invalid_arguments")

    profile = (context or {}).get("profile") or {}
    product = (context or {}).get("product") or {}

    parts = [clean]
    product_name = str(product.get("name") or "").strip()
    category = str(product.get("category") or profile.get("category") or "").strip()
    geo = (location or str(product.get("target_geography") or profile.get("location") or "")).strip()

    lowered = clean.lower()
    if product_name and product_name.lower() not in lowered:
        parts.append(product_name)
    elif category and category.lower() not in lowered:
        parts.append(category)

    if geo and geo.lower() not in lowered:
        parts.append(geo)
    if suffix and suffix.lower() not in lowered:
        parts.append(suffix)

    return " ".join(parts).strip()


async def search_competitors(
    query: str,
    location: str = "",
    context: dict[str, Any] | None = None,
    max_results: int = 5,
) -> dict[str, Any]:
    scoped = _build_scoped_query(query, context=context, location=location, suffix="competitors")
    res = await asyncio.to_thread(search_service.search_web, scoped, max_results=max_results, search_depth="basic")
    results = res.get("results") or []
    return {
        "tool": "search_competitors",
        "provider": "tavily",
        "query": scoped,
        "results": results,
        "source_url": results[0]["url"] if results else "",
        "cached": res.get("cached", False),
    }


async def search_market_research(
    query: str,
    context: dict[str, Any] | None = None,
    max_results: int = 5,
) -> dict[str, Any]:
    scoped = _build_scoped_query(query, context=context)
    res = await asyncio.to_thread(search_service.search_web, scoped, max_results=max_results, search_depth="basic")
    results = res.get("results") or []
    return {
        "tool": "search_market_research",
        "provider": "tavily",
        "query": scoped,
        "results": results,
        "source_url": results[0]["url"] if results else "",
        "cached": res.get("cached", False),
    }


async def search_industry_trends(
    query: str,
    context: dict[str, Any] | None = None,
    max_results: int = 5,
) -> dict[str, Any]:
    scoped = _build_scoped_query(query, context=context, suffix="trends")
    res = await asyncio.to_thread(search_service.search_web, scoped, max_results=max_results, search_depth="basic")
    results = res.get("results") or []
    return {
        "tool": "search_industry_trends",
        "provider": "tavily",
        "query": scoped,
        "results": results,
        "source_url": results[0]["url"] if results else "",
        "metric_note": "Web research via Tavily; does not fabricate Google Trends 0-100 index metrics.",
        "cached": res.get("cached", False),
    }


async def search_news(
    query: str,
    days: int = 7,
    context: dict[str, Any] | None = None,
    max_results: int = 5,
) -> dict[str, Any]:
    scoped = _build_scoped_query(query, context=context)
    res = await asyncio.to_thread(
        search_service.search_news, scoped, max_results=max_results, days=days, search_depth="basic"
    )
    results = res.get("results") or []
    return {
        "tool": "search_news",
        "provider": "tavily",
        "query": scoped,
        "results": results,
        "source_url": results[0]["url"] if results else "",
        "cached": res.get("cached", False),
    }
