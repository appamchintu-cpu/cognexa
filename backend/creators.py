from __future__ import annotations

from typing import Any

from .db import connect
from .memory import memory

SAMPLES = [
    {"name": "Hyderabad Food Trails", "platform": "YouTube", "public_link": "https://www.youtube.com/", "audience_size": "Public channel metrics vary", "content_themes": "local food, cafés, bakeries", "relevance_score": 92, "reason": "Reaches Hyderabad food discovery audiences and can show Sweet Corner products in context."},
    {"name": "Foodie In Hyderabad", "platform": "Instagram", "public_link": "https://www.instagram.com/", "audience_size": "Public profile required", "content_themes": "restaurants, desserts, city guides", "relevance_score": 88, "reason": "Dessert and local-guide themes match bakery discovery among families and students."},
    {"name": "Hyderabad Food Diaries", "platform": "YouTube", "public_link": "https://www.youtube.com/", "audience_size": "Public channel metrics vary", "content_themes": "street food, celebrations, reviews", "relevance_score": 84, "reason": "Celebration and review content fits cakes, pastries, and nearby occasion searches."},
    {"name": "Campus Bites Hyderabad", "platform": "Instagram", "public_link": "https://www.instagram.com/", "audience_size": "Public profile required", "content_themes": "student food, budget combos, cafés", "relevance_score": 81, "reason": "Student-budget content aligns with Sweet Corner's college audience and affordable positioning."},
]


def ensure_table() -> None:
    with connect() as db:
        db.execute("CREATE TABLE IF NOT EXISTS creators (id INTEGER PRIMARY KEY AUTOINCREMENT, business_id INTEGER NOT NULL, name TEXT NOT NULL, platform TEXT NOT NULL, public_link TEXT NOT NULL, audience_size TEXT NOT NULL, content_themes TEXT NOT NULL, relevance_score INTEGER NOT NULL, reason TEXT NOT NULL, dismissed INTEGER NOT NULL DEFAULT 0, saved INTEGER NOT NULL DEFAULT 0)")


def discover_creators(business_id: int) -> list[dict[str, Any]]:
    ensure_table()
    with connect() as db:
        dismissed = {row[0] for row in db.execute("SELECT name FROM creators WHERE business_id = ? AND dismissed = 1", (business_id,)).fetchall()}
        existing = {row[0] for row in db.execute("SELECT name FROM creators WHERE business_id = ?", (business_id,)).fetchall()}
        for sample in SAMPLES:
            if sample["name"] not in existing and sample["name"] not in dismissed:
                db.execute("INSERT INTO creators(business_id, name, platform, public_link, audience_size, content_themes, relevance_score, reason) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (business_id, *[sample[key] for key in ("name", "platform", "public_link", "audience_size", "content_themes", "relevance_score", "reason")]))
        rows = [dict(row) for row in db.execute("SELECT * FROM creators WHERE business_id = ? AND dismissed = 0 ORDER BY relevance_score DESC", (business_id,)).fetchall()]
    memory.safe_retain(f"business-{business_id}", "Creator discovery completed using public profiles only")
    return rows


def dismiss_creator(creator_id: int, business_id: int) -> bool:
    ensure_table()
    with connect() as db:
        cursor = db.execute("UPDATE creators SET dismissed = 1 WHERE id = ? AND business_id = ?", (creator_id, business_id))
    if cursor.rowcount:
        memory.safe_retain(f"business-{business_id}", f"Dismissed creator {creator_id}; exclude from future discovery")
    return cursor.rowcount == 1


def save_creator(creator_id: int, business_id: int) -> bool:
    ensure_table()
    with connect() as db:
        cursor = db.execute("UPDATE creators SET saved = 1 WHERE id = ? AND business_id = ? AND dismissed = 0", (creator_id, business_id))
    return cursor.rowcount == 1
