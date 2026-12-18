from __future__ import annotations

from typing import Any

from .db import connect, get_business

FIELDS = (
    "name",
    "description",
    "category",
    "target_audience",
    "positioning",
    "marketing_goal",
    "target_geography",
)


def _validate_name(db: Any, business_id: int, name: str, exclude_id: int | None = None) -> str:
    clean = (name or "").strip()
    if not clean:
        raise ValueError("Product name cannot be blank")
    query = "SELECT id FROM products WHERE business_id = ? AND LOWER(TRIM(name)) = LOWER(?)"
    params: list[Any] = [business_id, clean]
    if exclude_id is not None:
        query += " AND id != ?"
        params.append(exclude_id)
    if db.execute(query, tuple(params)).fetchone():
        raise ValueError(f"Product '{clean}' already exists for this business")
    return clean


def ensure_table() -> None:
    with connect() as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS products ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, business_id INTEGER NOT NULL, "
            "name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '', category TEXT NOT NULL DEFAULT '', "
            "target_audience TEXT NOT NULL DEFAULT '', positioning TEXT NOT NULL DEFAULT '', "
            "marketing_goal TEXT NOT NULL DEFAULT '', target_geography TEXT NOT NULL DEFAULT '', "
            "active INTEGER NOT NULL DEFAULT 0, "
            "FOREIGN KEY (business_id) REFERENCES businesses(id))"
        )


def create_product(business_id: int, data: dict[str, Any]) -> dict[str, Any]:
    ensure_table()
    with connect() as db:
        name = _validate_name(db, business_id, data.get("name", ""))
        cursor = db.execute(
            "INSERT INTO products(business_id, name, description, category, target_audience, positioning, marketing_goal, target_geography) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (business_id, name, *(data.get(field, "") for field in FIELDS[1:])),
        )
        product_id = cursor.lastrowid
    return get_product(business_id, product_id)  # type: ignore[return-value]


def list_products(business_id: int) -> list[dict[str, Any]]:
    ensure_table()
    with connect() as db:
        rows = db.execute("SELECT * FROM products WHERE business_id = ? ORDER BY id", (business_id,)).fetchall()
    return [dict(row) for row in rows]


def get_product(business_id: int, product_id: int) -> dict[str, Any] | None:
    ensure_table()
    with connect() as db:
        row = db.execute("SELECT * FROM products WHERE id = ? AND business_id = ?", (product_id, business_id)).fetchone()
    return dict(row) if row else None


def set_active_product(business_id: int, product_id: int) -> dict[str, Any] | None:
    product = get_product(business_id, product_id)
    if not product:
        return None
    with connect() as db:
        db.execute("UPDATE products SET active = 0 WHERE business_id = ?", (business_id,))
        db.execute("UPDATE products SET active = 1 WHERE id = ? AND business_id = ?", (product_id, business_id))
    return get_product(business_id, product_id)


def update_product(business_id: int, product_id: int, data: dict[str, Any]) -> dict[str, Any] | None:
    existing = get_product(business_id, product_id)
    if not existing:
        return None
    merged = {field: data.get(field, existing.get(field, "")) for field in FIELDS}
    with connect() as db:
        name = _validate_name(db, business_id, merged["name"], exclude_id=product_id)
        merged["name"] = name
        db.execute(
            "UPDATE products SET name = ?, description = ?, category = ?, target_audience = ?, "
            "positioning = ?, marketing_goal = ?, target_geography = ? WHERE id = ? AND business_id = ?",
            (*(merged[field] for field in FIELDS), product_id, business_id),
        )
    return get_product(business_id, product_id)


def delete_product(business_id: int, product_id: int) -> bool:
    existing = get_product(business_id, product_id)
    if not existing:
        return False
    with connect() as db:
        for table in ("posts", "competitors", "trend_observations", "recommendations", "campaigns"):
            try:
                db.execute(f"DELETE FROM {table} WHERE business_id = ? AND product_id = ?", (business_id, product_id))
            except Exception:
                pass
        db.execute("DELETE FROM products WHERE id = ? AND business_id = ?", (product_id, business_id))
        if existing.get("active"):
            next_row = db.execute("SELECT id FROM products WHERE business_id = ? ORDER BY id LIMIT 1", (business_id,)).fetchone()
            if next_row:
                db.execute("UPDATE products SET active = 1 WHERE id = ?", (next_row["id"],))
    return True
