from __future__ import annotations

from typing import Any
from .connectors.social import normalize, parse_csv
from .db import connect
from .memory import memory
from .scope import add_product_columns, ensure_product, product_filter


def ensure_table() -> None:
    with connect() as db:
        db.execute("CREATE TABLE IF NOT EXISTS posts (id INTEGER PRIMARY KEY AUTOINCREMENT, business_id INTEGER NOT NULL, post_type TEXT NOT NULL, topic TEXT NOT NULL, likes INTEGER NOT NULL, comments INTEGER NOT NULL, engagement INTEGER NOT NULL, date TEXT NOT NULL)")
        columns = {row[1] for row in db.execute("PRAGMA table_info(posts)")}
        for col in ("shares", "reach", "impressions", "platform", "external_id", "views"):
            if col not in columns:
                col_type = "TEXT DEFAULT 'manual'" if col == "platform" else "TEXT" if col == "external_id" else "INTEGER"
                db.execute(f"ALTER TABLE posts ADD COLUMN {col} {col_type}")
    # Add product_id column BEFORE creating index that references it
    add_product_columns("posts")
    # Create unique index for platform posts (after product_id exists)
    with connect() as db:
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS posts_platform_external ON posts(business_id, COALESCE(product_id, 0), platform, external_id) WHERE platform IS NOT NULL AND external_id IS NOT NULL")


def _opt_int(val: Any) -> int | None:
    if val is None or str(val).strip() == "":
        return None
    return max(0, int(val))


def add_post(business_id: int, data: dict[str, Any]) -> dict[str, Any]:
    ensure_table()
    product_id = data.get("product_id")
    if product_id is not None and not ensure_product(business_id, product_id):
        raise ValueError("Product not found")
    values = normalize(data, business_id)
    shares = _opt_int(data.get("shares"))
    reach = _opt_int(data.get("reach"))
    impressions = _opt_int(data.get("impressions"))
    with connect() as db:
        cursor = db.execute(
            "INSERT INTO posts(business_id, post_type, topic, likes, comments, engagement, date, product_id, shares, reach, impressions) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (*values, product_id, shares, reach, impressions),
        )
        row = db.execute("SELECT * FROM posts WHERE id = ?", (cursor.lastrowid,)).fetchone()
    result = dict(row)
    memory.safe_retain(f"business-{business_id}-product-{product_id}" if product_id else f"business-{business_id}", f"Logged post: {result}")
    return result


def list_posts(business_id: int, product_id: int | None = None) -> list[dict[str, Any]]:
    ensure_table()
    clause, params = product_filter(product_id)
    with connect() as db:
        return [dict(row) for row in db.execute(f"SELECT * FROM posts WHERE business_id = ?{clause} ORDER BY date DESC, id DESC", (business_id, *params)).fetchall()]


def import_posts(business_id: int, content: str, product_id: int | None = None) -> int:
    ensure_table()
    if product_id is not None and not ensure_product(business_id, product_id):
        raise ValueError("Product not found")
    rows = parse_csv(content)
    return sum(add_post(business_id, {**row, "product_id": product_id}) is not None for row in rows)


def clear_posts(business_id: int, product_id: int | None = None) -> int:
    ensure_table()
    clause, params = product_filter(product_id)
    with connect() as db:
        cursor = db.execute(f"DELETE FROM posts WHERE business_id = ?{clause}", (business_id, *params))
        return cursor.rowcount
