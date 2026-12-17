from __future__ import annotations

from typing import Any
from .db import connect, get_business


def ensure_product(business_id: int, product_id: int | None) -> dict[str, Any] | None:
    if not get_business(business_id):
        return None
    if product_id is None:
        return None
    with connect() as db:
        row = db.execute("SELECT * FROM products WHERE id = ? AND business_id = ?", (product_id, business_id)).fetchone()
    return dict(row) if row else None


def add_product_columns(table: str) -> None:
    with connect() as db:
        columns = {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
        if "product_id" not in columns:
            db.execute(f"ALTER TABLE {table} ADD COLUMN product_id INTEGER")


def product_filter(product_id: int | None, column: str = "product_id") -> tuple[str, tuple[Any, ...]]:
    return (f" AND {column} = ?", (product_id,)) if product_id is not None else (f" AND {column} IS NULL", ())
