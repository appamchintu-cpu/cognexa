"""Idempotent migration of legacy SQLite memories to Hindsight Cloud banks."""
from __future__ import annotations

import os
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .memory import memory

_SCOPE_RE = re.compile(r"^business-(\d+)(?:-product-(\d+))?$")


def _db_path() -> Path:
    return Path(os.getenv("MARKETMIND_DB", Path(__file__).with_name("marketmind.db")))


def migrate_legacy_memories(dry_run: bool = False) -> dict[str, Any]:
    path = _db_path()
    if not path.is_file():
        return {"migrated": 0, "skipped": 0, "already_migrated": 0, "banks": []}

    with sqlite3.connect(path, timeout=10) as db:
        db.row_factory = sqlite3.Row
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if "memories" not in tables:
            return {"migrated": 0, "skipped": 0, "already_migrated": 0, "banks": []}

        db.execute(
            """
            CREATE TABLE IF NOT EXISTS memory_migrations (
                legacy_id INTEGER PRIMARY KEY,
                legacy_bank TEXT NOT NULL,
                cloud_bank_id TEXT NOT NULL,
                migrated_at TEXT NOT NULL
            )
            """
        )
        done_ids = {r[0] for r in db.execute("SELECT legacy_id FROM memory_migrations").fetchall()}
        rows = db.execute("SELECT id, bank_id, text, created_at FROM memories ORDER BY id ASC").fetchall()

    migrated = 0
    skipped = 0
    already_migrated = 0
    banks_touched: set[str] = set()
    seen_texts: set[tuple[str, str]] = set()

    for row in rows:
        legacy_id = int(row["id"])
        legacy_bank = str(row["bank_id"] or "").strip()
        text = str(row["text"] or "").strip()
        if legacy_id in done_ids:
            already_migrated += 1
            continue
        match = _SCOPE_RE.match(legacy_bank)
        if not match or not text:
            skipped += 1
            continue
        business_id = int(match.group(1))
        product_id = int(match.group(2)) if match.group(2) else None
        dedup_key = (legacy_bank, text)
        if dedup_key in seen_texts:
            skipped += 1
            continue
        seen_texts.add(dedup_key)

        if dry_run:
            migrated += 1
            continue

        try:
            res = memory.retain_for_scope(
                business_id=business_id,
                product_id=product_id,
                content=text,
                context="sqlite_legacy_migration",
                document_id=f"sqlite-legacy-{legacy_id}",
            )
        except Exception:
            skipped += 1
            continue

        cloud_bank_id = res["bank_id"]
        banks_touched.add(cloud_bank_id)
        with sqlite3.connect(path, timeout=10) as db:
            db.execute(
                """
                INSERT OR IGNORE INTO memory_migrations(legacy_id, legacy_bank, cloud_bank_id, migrated_at)
                VALUES (?, ?, ?, ?)
                """,
                (legacy_id, legacy_bank, cloud_bank_id, datetime.now(timezone.utc).isoformat()),
            )
        migrated += 1

    return {
        "migrated": migrated,
        "skipped": skipped,
        "already_migrated": already_migrated,
        "banks": sorted(banks_touched),
    }


if __name__ == "__main__":
    try:
        summary = migrate_legacy_memories()
        print("Migration summary:", summary)
    finally:
        memory.close()
