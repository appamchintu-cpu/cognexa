from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Any

from .memory import memory

FIELDS = ("name", "category", "location", "audience", "products", "price_range", "goal", "brand_tone")
DEFAULT = {
    "name": "Sweet Corner",
    "category": "Bakery",
    "location": "Kukatpally, Hyderabad",
    "audience": "college students and families",
    "products": "cakes, pastries, cookies",
    "price_range": "affordable",
    "goal": "increase customer visits and orders",
    "brand_tone": "friendly, cheerful, casual",
}


def path() -> Path:
    return Path(os.getenv("MARKETMIND_DB", Path(__file__).with_name("marketmind.db")))


def connect() -> sqlite3.Connection:
    db = sqlite3.connect(path())
    db.row_factory = sqlite3.Row
    db.execute("CREATE TABLE IF NOT EXISTS businesses (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, category TEXT NOT NULL, location TEXT NOT NULL, audience TEXT NOT NULL, products TEXT NOT NULL, price_range TEXT NOT NULL, goal TEXT NOT NULL, brand_tone TEXT NOT NULL)")
    return db


def ensure_default() -> dict[str, Any]:
    created = False
    with connect() as db:
        row = db.execute("SELECT * FROM businesses WHERE id = 1").fetchone()
        if row is None:
            db.execute("INSERT INTO businesses(id, name, category, location, audience, products, price_range, goal, brand_tone) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?)", tuple(DEFAULT[field] for field in FIELDS))
            row = db.execute("SELECT * FROM businesses WHERE id = 1").fetchone()
            created = True
        result = dict(row)
    if created:
        memory.safe_retain("business-1", "Business profile: " + "; ".join(f"{field}: {result[field]}" for field in FIELDS))
    return result


def get_business(business_id: int) -> dict[str, Any] | None:
    ensure_default()
    with connect() as db:
        row = db.execute("SELECT * FROM businesses WHERE id = ?", (business_id,)).fetchone()
    return dict(row) if row else None


def save_business(business_id: int, data: dict[str, Any]) -> dict[str, Any]:
    values = tuple(data[field] for field in FIELDS)
    with connect() as db:
        db.execute("INSERT INTO businesses(id, name, category, location, audience, products, price_range, goal, brand_tone) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET name=excluded.name, category=excluded.category, location=excluded.location, audience=excluded.audience, products=excluded.products, price_range=excluded.price_range, goal=excluded.goal, brand_tone=excluded.brand_tone", (business_id, *values))
    memory.safe_retain(f"business-{business_id}", "Updated business profile: " + "; ".join(f"{field}: {data[field]}" for field in FIELDS))
    return get_business(business_id)  # type: ignore[return-value]
