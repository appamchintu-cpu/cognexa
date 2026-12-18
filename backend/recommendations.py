from __future__ import annotations
from typing import Any
from .db import connect
from .memory import memory
from .scope import add_product_columns, ensure_product, product_filter


def ensure_table() -> None:
    with connect() as db:
        db.execute("CREATE TABLE IF NOT EXISTS recommendations (id INTEGER PRIMARY KEY AUTOINCREMENT, business_id INTEGER NOT NULL, type TEXT NOT NULL, content TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'suggested', linked_post_id INTEGER, outcome_score REAL)")
    add_product_columns("recommendations")


def create_recommendation(business_id: int, rec_type: str, content: str, product_id: int | None = None) -> int:
    ensure_table()
    if product_id is not None and not ensure_product(business_id, product_id):
        raise ValueError("Product not found")
    with connect() as db:
        cursor = db.execute("INSERT INTO recommendations(business_id, type, content, product_id) VALUES (?, ?, ?, ?)", (business_id, rec_type, content, product_id))
    return int(cursor.lastrowid)


def update_status(rec_id: int, status: str, product_id: int | None = None) -> dict[str, Any] | None:
    if status not in {"suggested", "accepted", "published", "rejected"}:
        return None
    ensure_table()
    clause, params = product_filter(product_id)
    with connect() as db:
        db.execute(f"UPDATE recommendations SET status = ? WHERE id = ?{clause}", (status, rec_id, *params))
        row = db.execute(f"SELECT * FROM recommendations WHERE id = ?{clause}", (rec_id, *params)).fetchone()
    return dict(row) if row else None


def link_post(rec_id: int, post_id: int, product_id: int | None = None) -> dict[str, Any] | None:
    ensure_table()
    clause, params = product_filter(product_id)
    with connect() as db:
        row = db.execute(f"SELECT * FROM recommendations WHERE id = ?{clause}", (rec_id, *params)).fetchone()
        post = db.execute(f"SELECT id FROM posts WHERE id = ?{clause}", (post_id, *params)).fetchone()
        if not row or not post:
            return None
        db.execute("UPDATE recommendations SET linked_post_id = ? WHERE id = ?", (post_id, rec_id))
        row = db.execute("SELECT * FROM recommendations WHERE id = ?", (rec_id,)).fetchone()
    return dict(row) if row else None


def learn(business_id: int, product_id: int | None = None) -> dict[str, Any]:
    ensure_table()
    clause, params = product_filter(product_id, "r.product_id")
    post_clause, post_params = product_filter(product_id, "p.product_id")
    with connect() as db:
        rows = db.execute(f"SELECT r.*, p.engagement FROM recommendations r LEFT JOIN posts p ON p.id = r.linked_post_id WHERE r.business_id = ?{clause}{post_clause} AND r.status = 'published' AND r.linked_post_id IS NOT NULL", (business_id, *params, *post_params)).fetchall()
        average_clause, average_params = product_filter(product_id, "product_id")
        average = db.execute(f"SELECT AVG(engagement) FROM posts WHERE business_id = ?{average_clause}", (business_id, *average_params)).fetchone()[0] or 0
        lessons = []
        for row in rows:
            score = round(row["engagement"] / average, 2) if average else 0
            label = "worked" if score >= 1.2 else "failed" if score < 0.8 else "neutral"
            lesson = f"{row['content'][:80]} {label}: engagement was {score}x the logged average."
            db.execute("UPDATE recommendations SET outcome_score = ? WHERE id = ?", (score, row["id"]))
            lessons.append({"recommendation_id": row["id"], "label": label, "score": score, "lesson": lesson})
    bank = f"business-{business_id}-product-{product_id}" if product_id else f"business-{business_id}"
    for item in lessons:
        memory.safe_retain(bank, "Learning lesson: " + item["lesson"])
    return {"product_id": product_id, "average_engagement": round(average, 2), "lessons": lessons}


def lessons_for(business_id: int, product_id: int | None = None) -> list[dict[str, Any]]:
    ensure_table()
    clause, params = product_filter(product_id)
    with connect() as db:
        rows = db.execute(f"SELECT * FROM recommendations WHERE business_id = ?{clause} AND outcome_score IS NOT NULL ORDER BY id DESC", (business_id, *params)).fetchall()
    return [dict(row) for row in rows]
