"""API credentials storage and management in SQLite."""
import os
import sqlite3
from contextvars import ContextVar, Token
from datetime import datetime, timezone
from pathlib import Path


_REQUEST_KEYS: ContextVar[dict[str, str]] = ContextVar("request_keys", default={})


def set_request_keys(keys: dict[str, str]) -> Token:
    return _REQUEST_KEYS.set({key: value for key, value in keys.items() if value})


def reset_request_keys(token: Token) -> None:
    _REQUEST_KEYS.reset(token)


def get_request_key(key_name: str) -> str:
    return _REQUEST_KEYS.get().get(key_name, "")


def _db_path() -> str:
    """Get database path (same logic as db.py but without import)."""
    return os.getenv("MARKETMIND_DB", str(Path(__file__).parent / "marketmind.db"))


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(_db_path(), timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def ensure_table() -> None:
    """Create api_credentials table if it doesn't exist."""
    with _connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS api_credentials (
                key_name TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)


def get_credential(key_name: str) -> str:
    """Get request-scoped credential, then SQLite, then environment."""
    request_value = get_request_key(key_name)
    if request_value:
        return request_value
    ensure_table()
    with _connect() as db:
        row = db.execute("SELECT value FROM api_credentials WHERE key_name = ?", (key_name,)).fetchone()
        if row and row["value"]:
            return row["value"]
    return os.getenv(key_name, "")


def get_masked_credentials() -> dict[str, dict[str, str | bool]]:
    """Return masked status of all supported API keys."""
    ensure_table()
    keys = [
        "HINDSIGHT_API_URL",
        "HINDSIGHT_API_KEY",
        "TAVILY_API_KEY",
        "SERPAPI_API_KEY",
        "YOUTUBE_API_KEY",
        "SEARCHAPI_API_KEY",
    ]
    
    result = {}
    for key in keys:
        val = get_credential(key)
        # HINDSIGHT_API_URL can be shown unmasked
        if key == "HINDSIGHT_API_URL":
            result[key] = {"configured": bool(val), "value": val}
        else:
            result[key] = {"configured": bool(val), "value": "••••••••" if val else ""}
    
    return result


def save_credentials(data: dict[str, str]) -> dict[str, dict[str, str | bool]]:
    """
    Save updated credentials to SQLite.
    Ignore fields with value '••••••••' (keeps existing).
    Returns updated masked credentials.
    """
    ensure_table()
    now = datetime.now(timezone.utc).isoformat()
    
    with _connect() as db:
        for key_name, value in data.items():
            # Skip masked placeholder
            if value == "••••••••":
                continue
            
            # Empty string = delete credential (fall back to .env)
            if not value:
                db.execute("DELETE FROM api_credentials WHERE key_name = ?", (key_name,))
            else:
                db.execute("""
                    INSERT INTO api_credentials (key_name, value, updated_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(key_name) DO UPDATE SET
                        value = excluded.value,
                        updated_at = excluded.updated_at
                """, (key_name, value, now))
    
    return get_masked_credentials()
