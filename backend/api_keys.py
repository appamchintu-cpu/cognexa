"""API credentials storage and management in SQLite.

Resolution order for a key: request header (BYOK) -> SQLite -> environment.
Server-managed provider keys may hold several values (rotation/fallback pool);
see get_credential_pool().
"""
import os
import sqlite3
import threading
import time
from contextvars import ContextVar, Token
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


_REQUEST_KEYS: ContextVar[dict[str, str]] = ContextVar("request_keys", default={})

# (key_name, key_value) -> monotonic time until which the key is skipped.
_KEY_COOLDOWNS: dict[tuple[str, str], float] = {}
_COOLDOWN_LOCK = threading.Lock()

PROVIDER_KEYS = (
    "TAVILY_API_KEY",
    "SERPAPI_API_KEY",
    "YOUTUBE_API_KEY",
    "SEARCHAPI_API_KEY",
    "GOOGLE_TRENDS_API_KEY",
)
# User-supplied (BYOK) keys never fall back to server-managed values or expire.
BYOK_KEYS = ("HINDSIGHT_API_KEY", "HINDSIGHT_API_URL", "AI_API_KEY", "AI_BASE_URL", "AI_MODEL")


def set_request_keys(keys: dict[str, str]) -> Token:
    return _REQUEST_KEYS.set({key: value for key, value in keys.items() if value})


def reset_request_keys(token: Token) -> None:
    _REQUEST_KEYS.reset(token)


def get_request_key(key_name: str) -> str:
    return _REQUEST_KEYS.get().get(key_name, "")


def db_path() -> Path:
    """SQLite file: COGNEXA_DB wins, then legacy MARKETMIND_DB, then whichever file exists."""
    for var in ("COGNEXA_DB", "MARKETMIND_DB"):
        raw = os.getenv(var, "").strip()
        if raw:
            return Path(raw)
    legacy = Path(__file__).parent / "marketmind.db"
    return legacy if legacy.exists() else Path(__file__).parent / "cognexa.db"


def _db_path() -> str:
    """Get database path (same logic as db.py but without import)."""
    return str(db_path())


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
        if not server_hindsight_key_allowed():
            # Hindsight is strictly browser BYOK: purge any stale server-side rows.
            db.execute("DELETE FROM api_credentials WHERE key_name LIKE 'HINDSIGHT_%'")


def server_hindsight_key_allowed() -> bool:
    """Server-side HINDSIGHT_* credentials are ignored unless explicitly enabled.

    Users bring their own Hindsight key (X-Hindsight-Key header). A deployment's
    own key must never silently serve them, even if it leaks into env or SQLite.
    """
    return os.getenv("HINDSIGHT_ALLOW_SERVER_KEY", "").strip() == "1"


def get_credential(key_name: str) -> str:
    """Get request-scoped credential, then SQLite, then environment."""
    request_value = get_request_key(key_name)
    if request_value:
        return request_value
    if key_name.startswith("HINDSIGHT_") and not server_hindsight_key_allowed():
        return ""
    ensure_table()
    with _connect() as db:
        row = db.execute("SELECT value FROM api_credentials WHERE key_name = ?", (key_name,)).fetchone()
        if row and row["value"]:
            return row["value"]
    return os.getenv(key_name, "")


def managed_keys_active() -> bool:
    """False once MANAGED_KEYS_EXPIRES_AT (ISO-8601) has passed; empty/unparsable means active."""
    raw = os.getenv("MANAGED_KEYS_EXPIRES_AT", "").strip()
    if not raw:
        return True
    try:
        expires = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return True
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) < expires


def _raw_pool(key_name: str) -> list[str]:
    """Every distinct value configured for key_name, ignoring cooldowns."""
    keys: list[str] = []

    def add(raw: str) -> None:
        for part in (raw or "").split(","):
            clean = part.strip().strip('"').strip("'")
            if clean and clean not in keys:
                keys.append(clean)

    add(os.getenv(f"{key_name}S", ""))  # {name}S: TAVILY_API_KEY -> TAVILY_API_KEYS
    if key_name in PROVIDER_KEYS:
        # Provider keys are server-managed: env only, so a stale SQLite row
        # written by an old build can never override the deployment config.
        add(os.getenv(key_name, ""))
    else:
        add(get_credential(key_name))  # SQLite, then singular env var
    for idx in range(2, 6):  # TAVILY_API_KEY_2 .. _5
        add(os.getenv(f"{key_name}_{idx}", ""))
    return keys


def get_credential_pool(key_name: str) -> list[str]:
    """Ordered candidate keys for one provider.

    Request-scoped BYOK wins alone and is never subject to expiry. Server-held
    keys of any kind stop resolving once MANAGED_KEYS_EXPIRES_AT passes.
    Keys on cooldown sort last; if every key is cooling down they are all
    returned so the caller surfaces the real upstream error.
    """
    request_value = get_request_key(key_name)
    if request_value:
        return [request_value]
    if not managed_keys_active():
        return []

    keys = _raw_pool(key_name)
    now = time.monotonic()
    with _COOLDOWN_LOCK:
        available = [key for key in keys if _KEY_COOLDOWNS.get((key_name, key), 0.0) <= now]
    return available or keys


def is_key_cooling(key_name: str, key_value: str) -> bool:
    """True while a key is inside its failure cooldown window."""
    with _COOLDOWN_LOCK:
        return _KEY_COOLDOWNS.get((key_name, key_value), 0.0) > time.monotonic()


def mark_key_failed(key_name: str, key_value: str, status_code: int | None = None) -> None:
    """Cool a failing key down so the next call rotates straight to the fallback.

    401 = bad key (1h); 402/403/429 = quota or rate limit (15m); anything else 2m.
    """
    ttl = 3600.0 if status_code == 401 else (900.0 if status_code in (402, 403, 429) else 120.0)
    with _COOLDOWN_LOCK:
        _KEY_COOLDOWNS[(key_name, key_value)] = time.monotonic() + ttl


def pool_summary(key_name: str) -> dict[str, object]:
    """Non-secret diagnostics for one provider key: counts, cooldowns, expiry."""
    keys = _raw_pool(key_name)
    now = time.monotonic()
    with _COOLDOWN_LOCK:
        cooling = sum(1 for key in keys if _KEY_COOLDOWNS.get((key_name, key), 0.0) > now)
    return {
        "configured": bool(keys),
        "key_count": len(keys),
        "cooling_down": cooling,
        "managed": key_name not in BYOK_KEYS,
        "managed_active": managed_keys_active(),
        "expires_at": os.getenv("MANAGED_KEYS_EXPIRES_AT", "").strip() or None,
    }


def get_masked_credentials() -> dict[str, dict[str, Any]]:
    """Return masked status of all supported API keys."""
    ensure_table()
    result: dict[str, dict[str, object]] = {}
    for key in ("HINDSIGHT_API_URL", "HINDSIGHT_API_KEY", *PROVIDER_KEYS):
        if key == "HINDSIGHT_API_URL":
            val = get_credential(key)
            result[key] = {"configured": bool(val), "value": val}
        elif key in PROVIDER_KEYS:
            summary = pool_summary(key)
            result[key] = {"value": "\u2022\u2022\u2022\u2022\u2022\u2022\u2022\u2022" if summary["configured"] else "", **summary}
        else:
            val = get_credential(key)
            result[key] = {"configured": bool(val), "value": "\u2022\u2022\u2022\u2022\u2022\u2022\u2022\u2022" if val else ""}
    return result
