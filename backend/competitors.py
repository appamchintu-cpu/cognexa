from __future__ import annotations

import json
import os
import re
from typing import Any
from .ai_config import chat as ai_chat
from .db import connect, get_business
from .memory import memory
from .products import get_product
from .scope import add_product_columns, ensure_product, product_filter
from .search_service import search_service
from .search_tools import search_competitors

SAMPLES = [
    {"name": "Bakingo Kukatpally", "location": "Kukatpally, Hyderabad", "price_range": "affordable to mid-range", "posting_frequency": "3–4 posts/week", "content_types": "reels, product photos", "topics": "cakes, celebrations, offers", "engagement_trend": "steady", "source_url": "https://www.bakingo.com/"},
    {"name": "Conçu Banjara Hills", "location": "Hyderabad", "price_range": "mid-range to premium", "posting_frequency": "2–3 posts/week", "content_types": "reels, behind-the-scenes", "topics": "desserts, gifting, occasions", "engagement_trend": "steady", "source_url": "https://www.concu.in/"},
    {"name": "Karachi Bakery", "location": "Hyderabad", "price_range": "affordable to mid-range", "posting_frequency": "4–5 posts/week", "content_types": "product photos, festival posts", "topics": "cookies, gifts, festivals", "engagement_trend": "seasonal", "source_url": "https://www.karachibakery.com/"},
]


def ensure_table() -> None:
    with connect() as db:
        db.execute("CREATE TABLE IF NOT EXISTS competitors (id INTEGER PRIMARY KEY AUTOINCREMENT, business_id INTEGER NOT NULL, name TEXT NOT NULL, location TEXT NOT NULL, price_range TEXT NOT NULL, posting_frequency TEXT NOT NULL DEFAULT 'Not available', content_types TEXT NOT NULL DEFAULT 'Not available', topics TEXT NOT NULL DEFAULT 'Not available', engagement_trend TEXT NOT NULL DEFAULT 'Not available', source_url TEXT NOT NULL, source_note TEXT NOT NULL DEFAULT 'Public source; sample data', removed INTEGER NOT NULL DEFAULT 0)")
    add_product_columns("competitors")


def add_competitor(business_id: int, data: dict[str, Any]) -> dict[str, Any]:
    ensure_table()
    product_id = data.get("product_id")
    if product_id is not None and not ensure_product(business_id, product_id):
        raise ValueError("Product not found")
    fields = ("name", "location", "price_range", "posting_frequency", "content_types", "topics", "engagement_trend", "source_url", "source_note")
    values = [data.get(field, "Not available") for field in fields]
    with connect() as db:
        cursor = db.execute("INSERT INTO competitors(business_id, name, location, price_range, posting_frequency, content_types, topics, engagement_trend, source_url, source_note, product_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (business_id, *values, product_id))
        row = db.execute("SELECT * FROM competitors WHERE id = ?", (cursor.lastrowid,)).fetchone()
    result = dict(row)
    memory.safe_retain(f"business-{business_id}-product-{product_id}" if product_id else f"business-{business_id}", f"Competitor added: {result}")
    return result


def list_competitors(business_id: int, product_id: int | None = None) -> list[dict[str, Any]]:
    ensure_table()
    clause, params = product_filter(product_id)
    with connect() as db:
        return [dict(row) for row in db.execute(f"SELECT * FROM competitors WHERE business_id = ? AND removed = 0{clause} ORDER BY id", (business_id, *params)).fetchall()]


def discover_competitors(business_id: int, product_id: int | None = None) -> list[dict[str, Any]]:
    existing = {item["name"] for item in list_competitors(business_id, product_id)}
    for sample in SAMPLES:
        if sample["name"] not in existing:
            add_competitor(business_id, {**sample, "product_id": product_id})
    return list_competitors(business_id, product_id)


def _ai_curate_competitors(
    business: dict[str, Any],
    product: dict[str, Any] | None,
    locality: str,
    category: str,
    search_results: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    if not search_results:
        return []
    prompt = (
        "You are MarketMind's local competitor research agent. "
        "Given live Google Search results (titles, snippets, URLs), extract up to 5 real, relevant local competitors "
        "in the exact same business field and locality. "
        "Exclude the user's own business. Prefer actual shop/brand/studio names over generic listicle titles when possible, "
        "and ONLY use URLs that appear in the provided search results (never invent URLs). "
        "Return ONLY a JSON array of objects with keys: "
        "name, location, price_range, posting_frequency, content_types, topics, engagement_trend, source_url."
    )
    user_payload = {
        "own_business": {
            "name": business.get("name"),
            "category": business.get("category"),
            "location": business.get("location"),
        },
        "product": {
            "name": product.get("name"),
            "category": product.get("category"),
            "target_geography": product.get("target_geography"),
        }
        if product
        else None,
        "target_category": category,
        "target_locality": locality,
        "search_results": search_results,
    }
    try:
        raw = ai_chat(
            [
                {"role": "system", "content": prompt},
                {"role": "user", "content": json.dumps(user_payload, default=str)},
            ]
        )
        match = re.search(r"\[.*\]", raw or "", re.DOTALL)
        if not match:
            return []
        parsed = json.loads(match.group(0))
        if not isinstance(parsed, list):
            return []
        valid_urls = {
            str(r.get("url") or r.get("link") or "").strip()
            for r in search_results
            if r.get("url") or r.get("link")
        }
        curated: list[dict[str, Any]] = []
        for item in parsed[:5]:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "").strip()
            url = str(item.get("source_url") or "").strip()
            if not name or not url or url not in valid_urls:
                continue
            curated.append(
                {
                    "name": name[:120],
                    "location": str(item.get("location") or locality or "Local area")[:120],
                    "price_range": str(item.get("price_range") or "Public listing")[:80],
                    "posting_frequency": str(item.get("posting_frequency") or "Not available")[:80],
                    "content_types": str(item.get("content_types") or "Web / local listing")[:120],
                    "topics": str(item.get("topics") or category)[:120],
                    "engagement_trend": str(item.get("engagement_trend") or "Local competitor")[:80],
                    "source_url": url,
                    "source_note": "AI Agent + Tavily",
                }
            )
    except Exception:
        return []
    return curated


async def discover_competitors_async(
    business_id: int,
    product_id: int | None = None,
    refresh: bool = False,
) -> list[dict[str, Any]]:
    ensure_table()
    business = get_business(business_id) or {}
    product = get_product(business_id, product_id) if product_id else None

    use_live = search_service.is_configured() and os.getenv("MOCK_LLM", "").lower() != "true"
    if not use_live:
        return discover_competitors(business_id, product_id)

    sample_names = {s["name"] for s in SAMPLES}
    if refresh:
        clause, params = product_filter(product_id)
        placeholders = ",".join("?" for _ in sample_names)
        with connect() as db:
            db.execute(
                f"UPDATE competitors SET removed = 1 WHERE business_id = ?{clause} AND (source_note IN ('Public source; sample data', 'SearchApi.io Google Search', 'AI Agent + SearchApi.io', 'Tavily Web Search', 'AI Agent + Tavily') OR name IN ({placeholders}))",
                (business_id, *params, *sample_names),
            )

    current = list_competitors(business_id, product_id)
    has_non_sample = any(item["name"] not in sample_names for item in current)
    if current and has_non_sample and not refresh:
        return current

    category = (
        (product or {}).get("category")
        or (product or {}).get("name")
        or business.get("category")
        or business.get("products")
        or "local business"
    )
    locality = (
        (product or {}).get("target_geography")
        or business.get("location")
        or ""
    ).strip()
    own_name = str(business.get("name") or "").strip().lower()
    query = f"{category} {locality}".strip()

    try:
        res = await search_competitors(
            query,
            location=locality,
            context={"profile": business, "product": product or {}},
        )
        results = res.get("results") or []
    except Exception:
        results = []

    if results:
        if any(item["name"] in sample_names for item in current):
            clause, params = product_filter(product_id)
            placeholders = ",".join("?" for _ in sample_names)
            with connect() as db:
                db.execute(
                    f"UPDATE competitors SET removed = 1 WHERE business_id = ?{clause} AND (source_note = 'Public source; sample data' OR name IN ({placeholders}))",
                    (business_id, *params, *sample_names),
                )

        curated = _ai_curate_competitors(business, product, locality, str(category), results)
        existing = {item["name"] for item in list_competitors(business_id, product_id)}

        if curated:
            for comp in curated:
                if own_name and own_name in comp["name"].lower():
                    continue
                if comp["name"] not in existing:
                    add_competitor(business_id, {**comp, "product_id": product_id})
                    existing.add(comp["name"])
            return list_competitors(business_id, product_id)

        for item in results:
            title = str(item.get("title") or "").strip()
            link = str(item.get("url") or item.get("link") or "").strip()
            if not title or not link:
                continue
            if own_name and own_name in title.lower():
                continue
            if title not in existing:
                add_competitor(
                    business_id,
                    {
                        "name": title[:120],
                        "location": locality or "Local area",
                        "price_range": "Public listing",
                        "posting_frequency": "Not available",
                        "content_types": "Web / local listing",
                        "topics": str(category)[:120],
                        "engagement_trend": "Local search result",
                        "source_url": link,
                        "source_note": "Tavily Web Search",
                        "product_id": product_id,
                    },
                )
                existing.add(title)
        return list_competitors(business_id, product_id)

    return discover_competitors(business_id, product_id)


def remove_competitor(competitor_id: int) -> bool:
    ensure_table()
    with connect() as db:
        cursor = db.execute("UPDATE competitors SET removed = 1 WHERE id = ?", (competitor_id,))
    return cursor.rowcount == 1


def research_competitor(competitor_id: int) -> dict[str, Any] | None:
    ensure_table()
    with connect() as db:
        row = db.execute("SELECT * FROM competitors WHERE id = ? AND removed = 0", (competitor_id,)).fetchone()
    if not row:
        return None
    item = dict(row)
    item["suggestions"] = [f"Test a {item['content_types'].split(',')[0]} showing a signature product.", f"Use a local {item['topics'].split(',')[0]} angle.", "Compare offer and weekend formats against your next three posts."]
    memory.safe_retain(f"business-{item['business_id']}-product-{item.get('product_id')}" if item.get('product_id') else f"business-{item['business_id']}", f"Competitor research: {item['name']} from {item['source_url']}")
    return item
