from __future__ import annotations
from datetime import datetime, timezone
from typing import Any
from .db import connect
from .memory import memory
from .scope import ensure_product


def ensure_table() -> None:
    with connect() as db:
        db.execute("CREATE TABLE IF NOT EXISTS trend_observations (id INTEGER PRIMARY KEY AUTOINCREMENT, business_id INTEGER NOT NULL, product_id INTEGER NOT NULL, topic TEXT NOT NULL, value REAL, observation_date TEXT NOT NULL, source TEXT NOT NULL, source_url TEXT, geography TEXT, collected_at TEXT NOT NULL, verification TEXT NOT NULL DEFAULT 'unverified')")


def add_observation(business_id: int, data: dict[str, Any]) -> dict[str, Any]:
    ensure_table()
    product_id = data.get("product_id")
    if not ensure_product(business_id, product_id):
        raise ValueError("Product not found")
    fields = ("topic", "value", "observation_date", "source", "source_url", "geography", "verification")
    values = [data.get(field) for field in fields]
    values[3] = values[3] or "unknown"
    values[6] = values[6] or "unverified"
    with connect() as db:
        cursor = db.execute("INSERT INTO trend_observations(business_id, product_id, topic, value, observation_date, source, source_url, geography, collected_at, verification) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (business_id, product_id, *values[:7], datetime.now(timezone.utc).isoformat()))
        row = db.execute("SELECT * FROM trend_observations WHERE id = ?", (cursor.lastrowid,)).fetchone()
    result = dict(row)
    memory.safe_retain(f"business-{business_id}-product-{product_id}", f"Trend observation: {result}")
    return result


SAMPLE_TRENDS = [
    ("Festival and celebration cakes", "Local celebrations create timely demand for decorated cakes and gifting.", "Publish a festival pre-order reel with a clear order deadline.", "https://www.incredibleindia.gov.in/en/telangana/hyderabad"),
    ("Short-form bakery reels", "Short videos can show texture, decorating, and fresh products.", "Create two behind-the-scenes reels and compare results.", "https://www.youtube.com/creators/how-things-work/"),
    ("Student-budget combos", "Affordable bundles make value easy to understand.", "Test a weekday student combo.", "https://www.ondc.org/"),
    ("Weekend family occasions", "Families plan small celebrations around weekends.", "Run a Friday family treat carousel.", "https://www.incredibleindia.gov.in/en/telangana/hyderabad"),
    ("Local partnership content", "Public local partnerships can widen discovery.", "Propose a public cross-promotion.", "https://www.startupindia.gov.in/"),
]


def get_trends(business_id: int, product_id: int | None = None) -> list[dict[str, Any]]:
    ensure_table()
    if product_id is None:
        return [{"id": index + 1, "title": title, "what_it_is": what, "why_it_matters": "Legacy business-wide sample; not assigned to a product.", "suggested_action": action, "source_url": source, "source_date": "legacy-demo", "source_note": "demo data; legacy business scope", "product_id": None} for index, (title, what, action, source) in enumerate(SAMPLE_TRENDS)]
    if not ensure_product(business_id, product_id):
        raise ValueError("Product not found")
    with connect() as db:
        rows = db.execute("SELECT * FROM trend_observations WHERE business_id = ? AND product_id = ? ORDER BY observation_date DESC, id DESC", (business_id, product_id)).fetchall()
    return [dict(row) for row in rows]
