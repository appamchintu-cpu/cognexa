"""Hindsight Cloud memory service with server-side bank registry."""
from __future__ import annotations

import asyncio
import logging
import os
import re
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import api_keys

log = logging.getLogger(__name__)

_ENV_LOADED = False
_SCOPE_RE = re.compile(r"^business-(\d+)(?:-product-(\d+))?$")


def _load_env_file() -> None:
    global _ENV_LOADED
    if _ENV_LOADED:
        return
    _ENV_LOADED = True
    env_path = Path(__file__).resolve().parents[1] / ".env"
    if not env_path.is_file():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _db_path() -> Path:
    return api_keys.db_path()


class HindsightError(RuntimeError):
    def __init__(self, message: str, status_code: int = 502, code: str = "hindsight_error") -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code


def _classify_error(exc: Exception) -> HindsightError:
    if isinstance(exc, HindsightError):
        return exc
    msg = str(exc)
    lower = msg.lower()
    status = getattr(exc, "status", None) or getattr(exc, "status_code", None)
    if status in {401, 403} or "unauthorized" in lower or "invalid api key" in lower or "forbidden" in lower:
        return HindsightError("Hindsight Cloud authentication failed", status_code=401, code="hindsight_auth_error")
    if status == 402 or "insufficient" in lower or "credit" in lower or "quota" in lower or "payment required" in lower:
        return HindsightError("Hindsight Cloud insufficient credits", status_code=402, code="hindsight_insufficient_credits")
    if status == 429 or "rate limit" in lower or "too many requests" in lower:
        return HindsightError("Hindsight Cloud rate limit exceeded", status_code=429, code="hindsight_rate_limit")
    if "timeout" in lower or "timed out" in lower:
        return HindsightError("Hindsight Cloud request timed out", status_code=504, code="hindsight_timeout")
    return HindsightError(f"Hindsight Cloud request failed: {exc.__class__.__name__}", status_code=503, code="hindsight_unavailable")


class Memory:
    def __init__(self) -> None:
        _load_env_file()
        self.url = (api_keys.get_credential("HINDSIGHT_API_URL") or "https://api.hindsight.ai").rstrip("/")
        self.api_key = api_keys.get_credential("HINDSIGHT_API_KEY").strip()
        self.mode_setting = os.getenv("HINDSIGHT_MODE", "cloud").strip().lower()
        self.bank_prefix = os.getenv("HINDSIGHT_BANK_PREFIX", "marketmind").strip() or "marketmind"
        self.mode = "cloud"
        self._client: Any = None
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="hindsight-cloud")
        self._state_lock = threading.Lock()
        self._provisioned_banks: set[str] = set()
        self._health_cache: tuple[float, dict[str, Any]] | None = None

    def reload_config(self) -> None:
        """Reload API credentials from SQLite after Settings update."""
        self.url = (api_keys.get_credential("HINDSIGHT_API_URL") or "https://api.hindsight.ai").rstrip("/")
        self.api_key = api_keys.get_credential("HINDSIGHT_API_KEY").strip()
        with self._state_lock:
            self._client = None
            self._health_cache = None

    def validate_config(self) -> None:
        url, key = self._request_config()
        if self.mode_setting != "cloud":
            raise HindsightError("HINDSIGHT_MODE must be 'cloud'", status_code=500, code="hindsight_invalid_mode")
        if not url.startswith("https://"):
            raise HindsightError("HINDSIGHT_API_URL must use https:// for Hindsight Cloud", status_code=500, code="hindsight_invalid_url")
        if not key:
            raise HindsightError("HINDSIGHT_API_KEY is not configured", status_code=503, code="hindsight_not_configured")

    def _request_config(self) -> tuple[str, str]:
        url = (api_keys.get_request_key("HINDSIGHT_API_URL") or self.url).rstrip("/")
        key = api_keys.get_request_key("HINDSIGHT_API_KEY") or self.api_key
        return url, key

    def _get_client(self) -> Any:
        url, key = self._request_config()
        if api_keys.get_request_key("HINDSIGHT_API_KEY") or api_keys.get_request_key("HINDSIGHT_API_URL"):
            if not key:
                raise HindsightError("HINDSIGHT_API_KEY is not configured", status_code=503, code="hindsight_not_configured")
            from hindsight_client import Hindsight
            return Hindsight(base_url=url, api_key=key, timeout=15.0)
        if self._client is not None:
            return self._client
        self.validate_config()
        from hindsight_client import Hindsight

        self._client = Hindsight(base_url=self.url, api_key=self.api_key, timeout=15.0)
        return self._client

    def _call_sdk(self, fn: Any) -> Any:
        self.validate_config()
        # If tests injected a mock client directly, call it directly.
        if self._client is not None and type(self._client).__name__ != "Hindsight":
            return fn(self._client)
        # ContextVars do not cross the dedicated worker thread; request-scoped
        # clients therefore run directly and are never stored on the singleton.
        if api_keys.get_request_key("HINDSIGHT_API_KEY") or api_keys.get_request_key("HINDSIGHT_API_URL"):
            # Request-scoped clients are per-request; close them so their aiohttp
            # sessions don't leak. Never stored on the singleton.
            client = self._get_client()
            try:
                return fn(client)
            finally:
                close_fn = getattr(client, "close", None)
                if callable(close_fn):
                    try:
                        close_fn()
                    except Exception:
                        pass

        def invoke() -> Any:
            client = self._get_client()
            return fn(client)

        # Always run Hindsight SDK on the single dedicated worker thread so its
        # internal aiohttp session/loop never crosses threads.
        return self._executor.submit(invoke).result(timeout=20.0)

    def close(self) -> None:
        if self._client is not None:
            close_fn = getattr(self._client, "close", None)
            if callable(close_fn):
                try:
                    self._executor.submit(close_fn).result(timeout=3.0)
                except Exception:
                    pass
            self._client = None

    def _ensure_registry(self) -> None:
        path = _db_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(path, timeout=10) as db:
            db.execute("PRAGMA busy_timeout=10000")
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS memory_banks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id TEXT NOT NULL DEFAULT 'default',
                    business_id INTEGER NOT NULL,
                    product_id INTEGER,
                    bank_id TEXT NOT NULL UNIQUE,
                    mission TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    last_verified_at TEXT
                )
                """
            )

    def _validate_ownership(self, business_id: int, product_id: int | None) -> tuple[dict[str, Any], dict[str, Any] | None]:
        from .db import get_business
        from .scope import ensure_product

        business = get_business(business_id)
        if not business:
            raise HindsightError("Business not found", status_code=404, code="business_not_found")
        product = None
        if product_id is not None:
            product = ensure_product(business_id, product_id)
            if not product:
                raise HindsightError("Product not found for business", status_code=403, code="unauthorized_product_bank")
        return business, product

    def _canonical_bank_id(self, user_id: str, business_id: int, product_id: int | None) -> str:
        safe_user = re.sub(r"[^a-z0-9-]+", "-", user_id.lower()).strip("-") or "default"
        if product_id is not None:
            return f"{self.bank_prefix}-u-{safe_user}-b-{business_id}-p-{product_id}"
        return f"{self.bank_prefix}-u-{safe_user}-b-{business_id}"

    def _parse_scope(self, scope_or_bank: str) -> tuple[int, int | None]:
        match = _SCOPE_RE.match((scope_or_bank or "").strip())
        if not match:
            raise HindsightError("Arbitrary memory bank IDs are not permitted", status_code=403, code="unauthorized_bank")
        business_id = int(match.group(1))
        product_id = int(match.group(2)) if match.group(2) else None
        return business_id, product_id

    def resolve_bank(
        self,
        business_id: int,
        product_id: int | None = None,
        user_id: str = "default",
    ) -> dict[str, Any]:
        business, product = self._validate_ownership(business_id, product_id)
        self._ensure_registry()
        path = _db_path()
        with sqlite3.connect(path, timeout=10) as db:
            db.row_factory = sqlite3.Row
            if product_id is None:
                row = db.execute(
                    "SELECT * FROM memory_banks WHERE user_id = ? AND business_id = ? AND product_id IS NULL",
                    (user_id, business_id),
                ).fetchone()
            else:
                row = db.execute(
                    "SELECT * FROM memory_banks WHERE user_id = ? AND business_id = ? AND product_id = ?",
                    (user_id, business_id, product_id),
                ).fetchone()

            if row:
                record = dict(row)
            else:
                bank_id = self._canonical_bank_id(user_id, business_id, product_id)
                scope_label = f"{business['name']} / {product['name']}" if product else business["name"]
                mission = (
                    f"Remember marketing profile, campaign outcomes, audience insights, and performance lessons for {scope_label}."
                )
                now = datetime.now(timezone.utc).isoformat()
                db.execute(
                    """
                    INSERT OR IGNORE INTO memory_banks(user_id, business_id, product_id, bank_id, mission, created_at, last_verified_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (user_id, business_id, product_id, bank_id, mission, now, None),
                )
                row = db.execute("SELECT * FROM memory_banks WHERE bank_id = ?", (bank_id,)).fetchone()
                record = dict(row)

        if record.get("last_verified_at"):
            self._provisioned_banks.add(record["bank_id"])
        self._ensure_cloud_bank(record["bank_id"], record["mission"], business, product)
        return record

    def _ensure_cloud_bank(
        self,
        bank_id: str,
        mission: str,
        business: dict[str, Any],
        product: dict[str, Any] | None,
    ) -> None:
        with self._state_lock:
            if bank_id in self._provisioned_banks:
                return
            label = f"{business['name']} — {product['name']}" if product else business["name"]
            try:
                self._call_sdk(lambda client: client.create_bank(bank_id=bank_id, name=f"MarketMind: {label}", mission=mission))
            except Exception as exc:
                classified = _classify_error(exc)
                if classified.code in {"hindsight_auth_error", "hindsight_insufficient_credits", "hindsight_rate_limit", "hindsight_timeout"}:
                    raise classified from exc
                # Bank may already exist on Cloud; verify or continue only if not an auth/credit/rate error.
                log.info("Hindsight bank %s create_bank note: %s", bank_id, exc.__class__.__name__)
            self._provisioned_banks.add(bank_id)
        with sqlite3.connect(_db_path(), timeout=10) as db:
            db.execute(
                "UPDATE memory_banks SET last_verified_at = ? WHERE bank_id = ?",
                (datetime.now(timezone.utc).isoformat(), bank_id),
            )

    def list_banks(self, business_id: int | None = None, user_id: str = "default") -> list[dict[str, Any]]:
        self._ensure_registry()
        with sqlite3.connect(_db_path(), timeout=10) as db:
            db.row_factory = sqlite3.Row
            if business_id is not None:
                rows = db.execute(
                    "SELECT id, user_id, business_id, product_id, bank_id, mission, created_at, last_verified_at FROM memory_banks WHERE user_id = ? AND business_id = ? ORDER BY id ASC",
                    (user_id, business_id),
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT id, user_id, business_id, product_id, bank_id, mission, created_at, last_verified_at FROM memory_banks WHERE user_id = ? ORDER BY id ASC",
                    (user_id,),
                ).fetchall()
        return [dict(r) for r in rows]

    def health_check(self, live: bool = True) -> dict[str, Any]:
        import time

        url, key = self._request_config()
        request_scoped = bool(
            api_keys.get_request_key("HINDSIGHT_API_KEY")
            or api_keys.get_request_key("HINDSIGHT_API_URL")
        )

        if not live:
            try:
                self.validate_config()
                return {
                    "provider": "hindsight-cloud",
                    "mode": "cloud",
                    "configured": True,
                    "connected": True,
                    "url": url,
                }
            except Exception as exc:
                err = _classify_error(exc)
                return {
                    "provider": "hindsight-cloud",
                    "mode": "cloud",
                    "configured": bool(key),
                    "connected": False,
                    "url": url,
                    "error_code": err.code,
                    "error": str(err),
                }

        now = time.monotonic()
        # A BYOK request must never read or seed the shared cache: otherwise one
        # user's key/result answers health checks for every other user.
        if not request_scoped:
            with self._state_lock:
                if self._health_cache and (now - self._health_cache[0]) < 60.0:
                    return self._health_cache[1]

        try:
            self._call_sdk(lambda client: client.get_version())
            payload = {
                "provider": "hindsight-cloud",
                "mode": "cloud",
                "configured": True,
                "connected": True,
                "url": url,
            }
            if not request_scoped:
                with self._state_lock:
                    self._health_cache = (now, payload)
            return payload
        except Exception as exc:
            err = _classify_error(exc)
            return {
                "provider": "hindsight-cloud",
                "mode": "cloud",
                "configured": bool(key),
                "connected": False,
                "url": url,
                "error_code": err.code,
                "error": str(err),
            }

    def retain_for_scope(
        self,
        business_id: int,
        product_id: int | None,
        content: str,
        user_id: str = "default",
        context: str | None = None,
        tags: list[str] | None = None,
        document_id: str | None = None,
    ) -> dict[str, Any]:
        import time
        from .observability import log_memory_activity

        t0 = time.perf_counter()
        record = self.resolve_bank(business_id, product_id, user_id=user_id)
        try:
            self._call_sdk(
                lambda client: client.retain(
                    bank_id=record["bank_id"],
                    content=content,
                    context=context,
                    tags=tags,
                    document_id=document_id,
                )
            )
            log_memory_activity(
                user_id=user_id,
                business_id=business_id,
                product_id=product_id,
                bank_id=record["bank_id"],
                operation="retain",
                status="success",
                duration_ms=(time.perf_counter() - t0) * 1000,
                memories_retrieved_count=0,
            )
            return {"mode": "cloud", "bank_id": record["bank_id"], "stored": True}
        except Exception as exc:
            err = _classify_error(exc)
            log_memory_activity(
                user_id=user_id,
                business_id=business_id,
                product_id=product_id,
                bank_id=record["bank_id"],
                operation="retain",
                status="failed",
                duration_ms=(time.perf_counter() - t0) * 1000,
                memories_retrieved_count=0,
                error_category=err.code,
            )
            raise err from exc

    def recall_for_scope(
        self,
        business_id: int,
        product_id: int | None,
        query: str,
        user_id: str = "default",
        budget: str = "mid",
    ) -> dict[str, Any]:
        import time
        from .observability import log_memory_activity

        t0 = time.perf_counter()
        record = self.resolve_bank(business_id, product_id, user_id=user_id)
        try:
            result = self._call_sdk(lambda client: client.recall(bank_id=record["bank_id"], query=query, budget=budget))
            items = getattr(result, "results", None) or []
            log_memory_activity(
                user_id=user_id,
                business_id=business_id,
                product_id=product_id,
                bank_id=record["bank_id"],
                operation="recall",
                status="success",
                duration_ms=(time.perf_counter() - t0) * 1000,
                memories_retrieved_count=len(items),
            )
            return {
                "mode": "cloud",
                "bank_id": record["bank_id"],
                "results": [{"text": getattr(item, "text", str(item))} for item in items],
            }
        except Exception as exc:
            err = _classify_error(exc)
            log_memory_activity(
                user_id=user_id,
                business_id=business_id,
                product_id=product_id,
                bank_id=record["bank_id"],
                operation="recall",
                status="failed",
                duration_ms=(time.perf_counter() - t0) * 1000,
                memories_retrieved_count=0,
                error_category=err.code,
            )
            raise err from exc

    def reflect_for_scope(
        self,
        business_id: int,
        product_id: int | None,
        query: str,
        user_id: str = "default",
        budget: str = "low",
        context: str | None = None,
    ) -> dict[str, Any]:
        import time
        from .observability import log_memory_activity

        t0 = time.perf_counter()
        record = self.resolve_bank(business_id, product_id, user_id=user_id)
        try:
            result = self._call_sdk(
                lambda client: client.reflect(
                    bank_id=record["bank_id"],
                    query=query,
                    budget=budget,
                    context=context,
                )
            )
            text = getattr(result, "text", "") or ""
            log_memory_activity(
                user_id=user_id,
                business_id=business_id,
                product_id=product_id,
                bank_id=record["bank_id"],
                operation="reflect",
                status="success",
                duration_ms=(time.perf_counter() - t0) * 1000,
                memories_retrieved_count=1 if text else 0,
            )
            return {
                "mode": "cloud",
                "bank_id": record["bank_id"],
                "text": text,
            }
        except Exception as exc:
            err = _classify_error(exc)
            log_memory_activity(
                user_id=user_id,
                business_id=business_id,
                product_id=product_id,
                bank_id=record["bank_id"],
                operation="reflect",
                status="failed",
                duration_ms=(time.perf_counter() - t0) * 1000,
                memories_retrieved_count=0,
                error_category=err.code,
            )
            raise err from exc

    # Compatibility wrappers enforcing server-side scope validation (no arbitrary bank IDs)
    def retain(self, scope: str, content: str, **kwargs: Any) -> dict[str, Any]:
        business_id, product_id = self._parse_scope(scope)
        return self.retain_for_scope(business_id, product_id, content, **kwargs)

    def recall(self, scope: str, query: str, **kwargs: Any) -> dict[str, Any]:
        business_id, product_id = self._parse_scope(scope)
        return self.recall_for_scope(business_id, product_id, query, **kwargs)

    def reflect(self, scope: str, query: str, **kwargs: Any) -> dict[str, Any]:
        business_id, product_id = self._parse_scope(scope)
        return self.reflect_for_scope(business_id, product_id, query, **kwargs)

    def safe_retain(self, scope: str, content: str, **kwargs: Any) -> dict[str, Any] | None:
        try:
            return self.retain(scope, content, **kwargs)
        except Exception as exc:
            log.warning("Non-fatal Hindsight retain failed for %s: %s", scope, exc)
            return None
    
    def safe_retain_for_scope(self, business_id: int, product_id: int | None, content: str, **kwargs: Any) -> dict[str, Any] | None:
        """Wrapper for retain_for_scope that logs warnings instead of raising."""
        try:
            return self.retain_for_scope(business_id, product_id, content, **kwargs)
        except Exception as exc:
            log.warning("Non-fatal Hindsight retain_for_scope failed for business %s product %s: %s", business_id, product_id, exc)
            return None


memory = Memory()