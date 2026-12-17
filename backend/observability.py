"""AI execution logging, Hindsight memory activity logging, and performance aggregation."""
from __future__ import annotations

import contextvars
import json
import logging
import math
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any

from .db import path

log = logging.getLogger("marketmind.observability")

_CURRENT_REQUEST_ID: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "marketmind_request_id", default=None
)
_CURRENT_USER_ID: contextvars.ContextVar[str] = contextvars.ContextVar(
    "marketmind_user_id", default="default"
)


def new_request_id() -> str:
    return uuid.uuid4().hex[:16]


def set_request_context(request_id: str | None, user_id: str = "default") -> tuple[Any, Any]:
    tok_req = _CURRENT_REQUEST_ID.set(request_id)
    tok_usr = _CURRENT_USER_ID.set(user_id or "default")
    return tok_req, tok_usr


def reset_request_context(tokens: tuple[Any, Any]) -> None:
    tok_req, tok_usr = tokens
    _CURRENT_REQUEST_ID.reset(tok_req)
    _CURRENT_USER_ID.reset(tok_usr)


def current_request_id() -> str | None:
    return _CURRENT_REQUEST_ID.get()


def current_user_id() -> str:
    return _CURRENT_USER_ID.get()


def ensure_observability_tables() -> None:
    db_file = path()
    db_file.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_file, timeout=10) as db:
        db.execute("PRAGMA busy_timeout=10000")
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS ai_execution_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id TEXT NOT NULL,
                user_id TEXT NOT NULL DEFAULT 'default',
                business_id INTEGER NOT NULL,
                product_id INTEGER,
                intent TEXT NOT NULL,
                started_at TEXT NOT NULL,
                completed_at TEXT NOT NULL,
                total_ms REAL NOT NULL DEFAULT 0,
                cache_lookup_ms REAL NOT NULL DEFAULT 0,
                intent_ms REAL NOT NULL DEFAULT 0,
                sql_ms REAL NOT NULL DEFAULT 0,
                hindsight_recall_ms REAL NOT NULL DEFAULT 0,
                hindsight_reflect_ms REAL NOT NULL DEFAULT 0,
                search_ms REAL NOT NULL DEFAULT 0,
                llm_ms REAL NOT NULL DEFAULT 0,
                response_gen_ms REAL NOT NULL DEFAULT 0,
                llm_provider TEXT NOT NULL DEFAULT '',
                llm_model TEXT NOT NULL DEFAULT '',
                llm_call_count INTEGER NOT NULL DEFAULT 0,
                tool_calls_json TEXT NOT NULL DEFAULT '[]',
                sql_categories_json TEXT NOT NULL DEFAULT '[]',
                hindsight_recall_status TEXT NOT NULL DEFAULT 'skipped',
                hindsight_reflect_status TEXT NOT NULL DEFAULT 'skipped',
                tavily_status TEXT NOT NULL DEFAULT 'skipped',
                cache_hit INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'success',
                error_category TEXT NOT NULL DEFAULT ''
            )
            """
        )
        cols = {row[1] for row in db.execute("PRAGMA table_info(ai_execution_logs)").fetchall()}
        if "cache_lookup_ms" not in cols:
            db.execute("ALTER TABLE ai_execution_logs ADD COLUMN cache_lookup_ms REAL NOT NULL DEFAULT 0")
        db.execute(
            "CREATE INDEX IF NOT EXISTS idx_ai_exec_scope ON ai_execution_logs(user_id, business_id, product_id, started_at)"
        )
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS memory_activity_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id TEXT,
                user_id TEXT NOT NULL DEFAULT 'default',
                business_id INTEGER NOT NULL,
                product_id INTEGER,
                bank_id TEXT NOT NULL DEFAULT '',
                operation TEXT NOT NULL,
                status TEXT NOT NULL,
                duration_ms REAL NOT NULL DEFAULT 0,
                memories_retrieved_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                error_category TEXT NOT NULL DEFAULT ''
            )
            """
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS idx_mem_act_scope ON memory_activity_logs(user_id, business_id, product_id, created_at)"
        )


def log_ai_execution(record: dict[str, Any]) -> None:
    """Persist structured AI execution trace; never raise on logging failure."""
    try:
        ensure_observability_tables()
        tool_calls = record.get("tool_calls") or []
        sanitized_tools = [
            {"tool": str(t.get("tool") or ""), "status": str(t.get("status") or "")}
            for t in tool_calls
            if isinstance(t, dict)
        ]
        sql_cats = [str(c) for c in (record.get("sql_categories") or [])]

        with sqlite3.connect(path(), timeout=10) as db:
            db.execute(
                """
                INSERT INTO ai_execution_logs (
                    request_id, user_id, business_id, product_id, intent,
                    started_at, completed_at, total_ms, cache_lookup_ms,
                    intent_ms, sql_ms, hindsight_recall_ms, hindsight_reflect_ms,
                    search_ms, llm_ms, response_gen_ms,
                    llm_provider, llm_model, llm_call_count,
                    tool_calls_json, sql_categories_json,
                    hindsight_recall_status, hindsight_reflect_status, tavily_status,
                    cache_hit, status, error_category
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(record.get("request_id") or new_request_id()),
                    str(record.get("user_id") or "default"),
                    int(record.get("business_id") or 1),
                    record.get("product_id"),
                    str(record.get("intent") or "general"),
                    str(record.get("started_at") or datetime.now(timezone.utc).isoformat()),
                    str(record.get("completed_at") or datetime.now(timezone.utc).isoformat()),
                    round(float(record.get("total_ms") or 0.0), 2),
                    round(float(record.get("cache_lookup_ms") or 0.0), 2),
                    round(float(record.get("intent_ms") or 0.0), 2),
                    round(float(record.get("sql_ms") or 0.0), 2),
                    round(float(record.get("hindsight_recall_ms") or 0.0), 2),
                    round(float(record.get("hindsight_reflect_ms") or 0.0), 2),
                    round(float(record.get("search_ms") or 0.0), 2),
                    round(float(record.get("llm_ms") or 0.0), 2),
                    round(float(record.get("response_gen_ms") or 0.0), 2),
                    str(record.get("llm_provider") or ""),
                    str(record.get("llm_model") or ""),
                    int(record.get("llm_call_count") or 0),
                    json.dumps(sanitized_tools),
                    json.dumps(sql_cats),
                    str(record.get("hindsight_recall_status") or "skipped"),
                    str(record.get("hindsight_reflect_status") or "skipped"),
                    str(record.get("tavily_status") or "skipped"),
                    1 if record.get("cache_hit") else 0,
                    str(record.get("status") or "success"),
                    str(record.get("error_category") or ""),
                ),
            )
        log.info(
            "ai_execution %s",
            json.dumps(
                {
                    "request_id": record.get("request_id"),
                    "business_id": record.get("business_id"),
                    "product_id": record.get("product_id"),
                    "intent": record.get("intent"),
                    "total_ms": round(float(record.get("total_ms") or 0.0), 2),
                    "llm_calls": int(record.get("llm_call_count") or 0),
                    "cache_hit": bool(record.get("cache_hit")),
                    "status": record.get("status") or "success",
                }
            ),
        )
    except Exception as exc:
        log.warning("ai_execution_log_failed err=%s", exc.__class__.__name__)


def log_memory_activity(
    *,
    request_id: str | None = None,
    user_id: str = "default",
    business_id: int,
    product_id: int | None,
    bank_id: str,
    operation: str,
    status: str,
    duration_ms: float,
    memories_retrieved_count: int = 0,
    error_category: str = "",
) -> None:
    """Persist Hindsight memory operation metadata; never raise on logging failure."""
    try:
        ensure_observability_tables()
        req_id = request_id if request_id is not None else current_request_id()
        now = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(path(), timeout=10) as db:
            db.execute(
                """
                INSERT INTO memory_activity_logs (
                    request_id, user_id, business_id, product_id, bank_id,
                    operation, status, duration_ms, memories_retrieved_count,
                    created_at, error_category
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    req_id,
                    str(user_id or "default"),
                    int(business_id),
                    product_id,
                    str(bank_id or ""),
                    str(operation),
                    str(status),
                    round(float(duration_ms), 2),
                    int(memories_retrieved_count),
                    now,
                    str(error_category or ""),
                ),
            )
    except Exception as exc:
        log.warning("memory_activity_log_failed op=%s err=%s", operation, exc.__class__.__name__)


def _percentile(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    k = (len(sorted_vals) - 1) * p
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return round(sorted_vals[int(k)], 2)
    return round(sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f), 2)


def get_performance_summary(
    *,
    user_id: str = "default",
    business_id: int = 1,
    product_id: int | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    recent_limit: int = 15,
) -> dict[str, Any]:
    ensure_observability_tables()
    clauses = ["user_id = ?", "business_id = ?"]
    params: list[Any] = [user_id, business_id]
    if product_id is not None:
        clauses.append("product_id = ?")
        params.append(product_id)
    if start_date:
        clauses.append("started_at >= ?")
        params.append(start_date)
    if end_date:
        clauses.append("started_at <= ?")
        params.append(end_date if "T" in end_date else f"{end_date}T23:59:59")

    where_sql = " AND ".join(clauses)
    with sqlite3.connect(path(), timeout=10) as db:
        db.row_factory = sqlite3.Row
        rows = [
            dict(r)
            for r in db.execute(
                f"SELECT * FROM ai_execution_logs WHERE {where_sql} ORDER BY id DESC",
                tuple(params),
            ).fetchall()
        ]

        mem_clauses = ["user_id = ?", "business_id = ?"]
        mem_params: list[Any] = [user_id, business_id]
        if product_id is not None:
            mem_clauses.append("product_id = ?")
            mem_params.append(product_id)
        if start_date:
            mem_clauses.append("created_at >= ?")
            mem_params.append(start_date)
        if end_date:
            mem_clauses.append("created_at <= ?")
            mem_params.append(end_date if "T" in end_date else f"{end_date}T23:59:59")
        mem_where = " AND ".join(mem_clauses)
        mem_counts = db.execute(
            f"SELECT operation, COUNT(*) AS cnt FROM memory_activity_logs WHERE {mem_where} GROUP BY operation",
            tuple(mem_params),
        ).fetchall()

    total = len(rows)
    successful = sum(1 for r in rows if r["status"] == "success")
    failed = total - successful
    durations = sorted(float(r["total_ms"]) for r in rows)
    avg_dur = round(sum(durations) / total, 2) if total else 0.0
    median_dur = _percentile(durations, 0.50)
    p95_dur = _percentile(durations, 0.95)
    avg_llm = round(sum(int(r["llm_call_count"]) for r in rows) / total, 2) if total else 0.0
    cache_hits = sum(1 for r in rows if r["cache_hit"])
    cache_rate = round((cache_hits / total) * 100.0, 2) if total else 0.0

    tavily_ops = 0
    for r in rows:
        try:
            tavily_ops += len(json.loads(r["tool_calls_json"] or "[]"))
        except Exception:
            pass

    hindsight_ops = {"retain": 0, "recall": 0, "reflect": 0}
    for mc in mem_counts:
        op = mc["operation"]
        if op in hindsight_ops:
            hindsight_ops[op] = int(mc["cnt"])
    hindsight_ops["total"] = sum(hindsight_ops.values())

    recent = []
    for r in rows[:recent_limit]:
        try:
            tools = json.loads(r["tool_calls_json"] or "[]")
        except Exception:
            tools = []
        recent.append(
            {
                "request_id": r["request_id"],
                "intent": r["intent"],
                "total_ms": r["total_ms"],
                "llm_call_count": r["llm_call_count"],
                "llm_model": r["llm_model"],
                "hindsight_recall_status": r["hindsight_recall_status"],
                "hindsight_reflect_status": r["hindsight_reflect_status"],
                "tavily_status": r["tavily_status"],
                "tool_count": len(tools),
                "cache_hit": bool(r["cache_hit"]),
                "status": r["status"],
                "error_category": r["error_category"],
                "started_at": r["started_at"],
            }
        )

    return {
        "total_requests": total,
        "successful_requests": successful,
        "failed_requests": failed,
        "avg_duration_ms": avg_dur,
        "median_duration_ms": median_dur,
        "p95_duration_ms": p95_dur,
        "avg_llm_calls": avg_llm,
        "hindsight_operations": hindsight_ops,
        "tavily_operations": tavily_ops,
        "cache_hit_rate": cache_rate,
        "recent_requests": recent,
    }


def _activity_label(operation: str, status: str) -> str:
    if status != "success":
        return "Failed operation"
    if operation == "retain":
        return "Memory saved"
    if operation == "recall":
        return "Memory retrieved"
    if operation == "reflect":
        return "Reflection performed"
    return operation


def get_memory_activity(
    *,
    user_id: str = "default",
    business_id: int = 1,
    product_id: int | None = None,
    operation: str | None = None,
    status: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> dict[str, Any]:
    ensure_observability_tables()
    clauses = ["user_id = ?", "business_id = ?"]
    params: list[Any] = [user_id, business_id]
    if product_id is not None:
        clauses.append("product_id = ?")
        params.append(product_id)
    if operation:
        clauses.append("operation = ?")
        params.append(operation)
    if status:
        clauses.append("status = ?")
        params.append(status)

    where_sql = " AND ".join(clauses)
    safe_limit = max(1, min(int(limit), 100))
    safe_offset = max(0, int(offset))

    with sqlite3.connect(path(), timeout=10) as db:
        db.row_factory = sqlite3.Row
        total = int(
            db.execute(
                f"SELECT COUNT(*) FROM memory_activity_logs WHERE {where_sql}",
                tuple(params),
            ).fetchone()[0]
        )
        rows = [
            dict(r)
            for r in db.execute(
                f"""
                SELECT id, request_id, user_id, business_id, product_id, bank_id,
                       operation, status, duration_ms, memories_retrieved_count,
                       created_at, error_category
                FROM memory_activity_logs
                WHERE {where_sql}
                ORDER BY id DESC
                LIMIT ? OFFSET ?
                """,
                (*params, safe_limit, safe_offset),
            ).fetchall()
        ]

    for row in rows:
        row["label"] = _activity_label(row["operation"], row["status"])

    return {
        "items": rows,
        "total": total,
        "limit": safe_limit,
        "offset": safe_offset,
        "has_more": (safe_offset + len(rows)) < total,
    }
