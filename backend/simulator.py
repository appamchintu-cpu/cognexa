"""Customer Mind Simulator (Phase 3.0 MVP)."""
from __future__ import annotations

import json
import logging
import re
import sqlite3
from datetime import datetime, timezone
from typing import Any

from .ai_config import chat as ai_chat, get_config as get_ai_config
from .db import get_business, path as db_path
from .memory import memory
from .products import get_product

logger = logging.getLogger(__name__)

DISCLAIMER = (
    "AI-generated hypothetical customer perspectives for exploratory planning only. "
    "These reactions are simulated and do not represent real customer feedback or survey results."
)


class SimulationValidationError(ValueError):
    """Raised when simulation input or structured AI output fails validation."""


class SimulationProviderError(RuntimeError):
    """Raised when the configured AI gateway is unavailable or fails."""


def _ensure_table() -> None:
    with sqlite3.connect(db_path(), timeout=10) as db:
        db.execute("PRAGMA busy_timeout=10000")
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS customer_simulations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL DEFAULT 'default',
                business_id INTEGER NOT NULL,
                product_id INTEGER,
                product_name TEXT NOT NULL,
                product_description TEXT NOT NULL,
                product_category TEXT NOT NULL,
                price TEXT NOT NULL,
                key_features_json TEXT NOT NULL,
                target_audience TEXT NOT NULL,
                target_market TEXT NOT NULL,
                perspectives_json TEXT NOT NULL,
                consolidated_json TEXT NOT NULL,
                llm_provider TEXT NOT NULL DEFAULT '',
                llm_model TEXT NOT NULL DEFAULT '',
                hindsight_status TEXT NOT NULL DEFAULT 'skipped',
                created_at TEXT NOT NULL
            )
            """
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS idx_sim_scope ON customer_simulations(user_id, business_id, product_id, created_at)"
        )


def _clean_text(value: Any, field: str, max_len: int) -> str:
    text = str(value or "").strip()
    if not text:
        raise SimulationValidationError(f"{field} is required")
    if len(text) > max_len:
        raise SimulationValidationError(f"{field} must be at most {max_len} characters")
    return text


def _clean_str_list(value: Any, field: str, min_items: int = 1, max_items: int = 15) -> list[str]:
    if isinstance(value, str):
        items = [line.strip(" -•\t") for line in re.split(r"[\n,]+", value) if line.strip(" -•\t")]
    elif isinstance(value, list):
        items = [str(item).strip() for item in value if str(item or "").strip()]
    else:
        raise SimulationValidationError(f"{field} must be a list of strings")
    if len(items) < min_items:
        raise SimulationValidationError(f"{field} must include at least {min_items} item(s)")
    return items[:max_items]


def validate_simulation_input(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "product_name": _clean_text(payload.get("product_name"), "product_name", 160),
        "product_description": _clean_text(payload.get("product_description"), "product_description", 2000),
        "product_category": _clean_text(payload.get("product_category"), "product_category", 120),
        "price": _clean_text(payload.get("price"), "price", 80),
        "key_features": _clean_str_list(payload.get("key_features"), "key_features", min_items=1, max_items=15),
        "target_audience": _clean_text(payload.get("target_audience"), "target_audience", 300),
        "target_market": _clean_text(payload.get("target_market"), "target_market", 200),
    }


def _extract_json_object(raw: str) -> dict[str, Any]:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise SimulationValidationError("AI response did not contain a JSON object")
    try:
        parsed = json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise SimulationValidationError(f"AI response returned invalid JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        raise SimulationValidationError("AI response root must be a JSON object")
    return parsed


def _parse_and_validate_ai_output(raw: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    data = _extract_json_object(raw)
    raw_perspectives = data.get("perspectives")
    if not isinstance(raw_perspectives, list) or not (5 <= len(raw_perspectives) <= 8):
        raise SimulationValidationError("AI response must include between 5 and 8 distinct customer perspectives")

    perspectives: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    for idx, item in enumerate(raw_perspectives):
        if not isinstance(item, dict):
            raise SimulationValidationError(f"Perspective {idx + 1} must be an object")
        name = _clean_text(item.get("persona_name"), f"perspectives[{idx}].persona_name", 100)
        key = name.lower()
        if key in seen_names:
            raise SimulationValidationError(f"Duplicate perspective persona_name: {name}")
        seen_names.add(key)
        perspectives.append(
            {
                "persona_name": name,
                "customer_mentality": _clean_text(
                    item.get("customer_mentality"), f"perspectives[{idx}].customer_mentality", 600
                ),
                "positive_reactions": _clean_str_list(
                    item.get("positive_reactions"), f"perspectives[{idx}].positive_reactions", min_items=1, max_items=6
                ),
                "negative_reactions": _clean_str_list(
                    item.get("negative_reactions"), f"perspectives[{idx}].negative_reactions", min_items=1, max_items=6
                ),
                "missing_expectations": _clean_str_list(
                    item.get("missing_expectations"), f"perspectives[{idx}].missing_expectations", min_items=1, max_items=6
                ),
                "purchase_objections": _clean_str_list(
                    item.get("purchase_objections"), f"perspectives[{idx}].purchase_objections", min_items=1, max_items=6
                ),
                "convincing_factors": _clean_str_list(
                    item.get("convincing_factors"), f"perspectives[{idx}].convincing_factors", min_items=1, max_items=6
                ),
            }
        )

    raw_cons = data.get("consolidated")
    if not isinstance(raw_cons, dict):
        raise SimulationValidationError("AI response must include a consolidated analysis object")

    consolidated = {
        "potential_strengths": _clean_str_list(raw_cons.get("potential_strengths"), "consolidated.potential_strengths", 1, 8),
        "potential_weaknesses": _clean_str_list(raw_cons.get("potential_weaknesses"), "consolidated.potential_weaknesses", 1, 8),
        "missing_features": _clean_str_list(raw_cons.get("missing_features"), "consolidated.missing_features", 1, 8),
        "purchase_barriers": _clean_str_list(raw_cons.get("purchase_barriers"), "consolidated.purchase_barriers", 1, 8),
        "selling_points": _clean_str_list(raw_cons.get("selling_points"), "consolidated.selling_points", 1, 8),
        "improvement_recommendations": _clean_str_list(
            raw_cons.get("improvement_recommendations"), "consolidated.improvement_recommendations", 1, 8
        ),
        "overall_assessment": _clean_text(raw_cons.get("overall_assessment"), "consolidated.overall_assessment", 1500),
    }
    return perspectives, consolidated


def _build_prompt(
    validated: dict[str, Any],
    business: dict[str, Any],
    product: dict[str, Any] | None,
) -> list[dict[str, str]]:
    system = (
        "You are a senior product & customer research simulator. "
        "Return ONLY valid JSON with no markdown or extra commentary. "
        "Generate 6 distinct, realistic hypothetical customer perspectives (between 5 and 8) and a consolidated analysis. "
        "Each perspective must represent a genuinely different buyer mindset (e.g., Price-conscious customer, "
        "Quality-conscious customer, Practical customer, First-time buyer, Premium-product buyer, "
        "Convenience-focused customer, Skeptical customer). Do not repeat identical perspectives under different names. "
        "Do NOT invent fake survey percentages or claim real customer feedback. "
        "JSON schema:\n"
        "{\n"
        '  "perspectives": [\n'
        "    {\n"
        '      "persona_name": "string",\n'
        '      "customer_mentality": "string",\n'
        '      "positive_reactions": ["string"],\n'
        '      "negative_reactions": ["string"],\n'
        '      "missing_expectations": ["string"],\n'
        '      "purchase_objections": ["string"],\n'
        '      "convincing_factors": ["string"]\n'
        "    }\n"
        "  ],\n"
        '  "consolidated": {\n'
        '    "potential_strengths": ["string"],\n'
        '    "potential_weaknesses": ["string"],\n'
        '    "missing_features": ["string"],\n'
        '    "purchase_barriers": ["string"],\n'
        '    "selling_points": ["string"],\n'
        '    "improvement_recommendations": ["string"],\n'
        '    "overall_assessment": "string"\n'
        "  }\n"
        "}"
    )
    user_payload = {
        "business_context": {
            "name": business.get("name"),
            "category": business.get("category"),
            "location": business.get("location"),
            "brand_tone": business.get("brand_tone"),
        },
        "selected_product_context": (
            {
                "name": product.get("name"),
                "positioning": product.get("positioning"),
                "marketing_goal": product.get("marketing_goal"),
            }
            if product
            else None
        ),
        "simulation_product": validated,
    }
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": json.dumps(user_payload)},
    ]


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "business_id": row["business_id"],
        "product_id": row["product_id"],
        "product_name": row["product_name"],
        "product_description": row["product_description"],
        "product_category": row["product_category"],
        "price": row["price"],
        "key_features": json.loads(row["key_features_json"]),
        "target_audience": row["target_audience"],
        "target_market": row["target_market"],
        "perspectives": json.loads(row["perspectives_json"]),
        "consolidated": json.loads(row["consolidated_json"]),
        "llm_provider": row["llm_provider"],
        "llm_model": row["llm_model"],
        "hindsight_status": row["hindsight_status"],
        "created_at": row["created_at"],
        "is_hypothetical": True,
        "disclaimer": DISCLAIMER,
    }


def run_simulation(
    business_id: int,
    product_id: int | None,
    payload: dict[str, Any],
    user_id: str = "default",
) -> dict[str, Any]:
    _ensure_table()
    business = get_business(business_id)
    if not business:
        raise SimulationValidationError("Business not found")
    product = get_product(business_id, product_id) if product_id is not None else None
    validated = validate_simulation_input(payload)

    messages = _build_prompt(validated, business, product)
    try:
        raw_reply = ai_chat(messages, temperature=0.4)
    except RuntimeError as exc:
        raise SimulationProviderError(str(exc)) from exc

    if raw_reply is None:
        raise SimulationProviderError("AI provider is not configured. Configure an AI model in Settings first.")

    perspectives, consolidated = _parse_and_validate_ai_output(raw_reply)
    cfg = get_ai_config()
    llm_provider = str(cfg.get("provider") or "")
    llm_model = str(cfg.get("model") or "")
    created_at = datetime.now(timezone.utc).isoformat()

    # Retain only consolidated business learnings once per simulation (never per perspective).
    hindsight_status = "skipped"
    try:
        learning_summary = (
            f"Customer Mind Simulation for {validated['product_name']} ({validated['product_category']}, {validated['price']}): "
            f"Strengths: {'; '.join(consolidated['potential_strengths'][:3])}. "
            f"Key barriers: {'; '.join(consolidated['purchase_barriers'][:3])}. "
            f"Top improvements: {'; '.join(consolidated['improvement_recommendations'][:3])}."
        )
        memory.retain_for_scope(
            business_id,
            product_id,
            learning_summary,
            user_id=user_id,
            context="customer_mind_simulation",
            tags=["customer-simulator"],
        )
        hindsight_status = "retained"
    except Exception as exc:
        hindsight_status = "failed"
        logger.warning("simulator_hindsight_retain_failed err=%s", exc.__class__.__name__)

    with sqlite3.connect(db_path(), timeout=10) as db:
        db.row_factory = sqlite3.Row
        cur = db.execute(
            """
            INSERT INTO customer_simulations (
                user_id, business_id, product_id,
                product_name, product_description, product_category, price,
                key_features_json, target_audience, target_market,
                perspectives_json, consolidated_json,
                llm_provider, llm_model, hindsight_status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                business_id,
                product_id,
                validated["product_name"],
                validated["product_description"],
                validated["product_category"],
                validated["price"],
                json.dumps(validated["key_features"]),
                validated["target_audience"],
                validated["target_market"],
                json.dumps(perspectives),
                json.dumps(consolidated),
                llm_provider,
                llm_model,
                hindsight_status,
                created_at,
            ),
        )
        row = db.execute("SELECT * FROM customer_simulations WHERE id = ?", (cur.lastrowid,)).fetchone()
    return _row_to_dict(row)


def list_simulations(
    user_id: str,
    business_id: int,
    product_id: int | None = None,
    limit: int = 20,
) -> list[dict[str, Any]]:
    _ensure_table()
    safe_limit = max(1, min(limit, 50))
    with sqlite3.connect(db_path(), timeout=10) as db:
        db.row_factory = sqlite3.Row
        if product_id is not None:
            rows = db.execute(
                """
                SELECT * FROM customer_simulations
                WHERE user_id = ? AND business_id = ? AND product_id = ?
                ORDER BY id DESC LIMIT ?
                """,
                (user_id, business_id, product_id, safe_limit),
            ).fetchall()
        else:
            rows = db.execute(
                """
                SELECT * FROM customer_simulations
                WHERE user_id = ? AND business_id = ? AND product_id IS NULL
                ORDER BY id DESC LIMIT ?
                """,
                (user_id, business_id, safe_limit),
            ).fetchall()
    return [_row_to_dict(r) for r in rows]


def get_simulation(
    simulation_id: int,
    user_id: str,
    business_id: int,
    product_id: int | None = None,
) -> dict[str, Any] | None:
    _ensure_table()
    with sqlite3.connect(db_path(), timeout=10) as db:
        db.row_factory = sqlite3.Row
        if product_id is not None:
            row = db.execute(
                """
                SELECT * FROM customer_simulations
                WHERE id = ? AND user_id = ? AND business_id = ? AND product_id = ?
                """,
                (simulation_id, user_id, business_id, product_id),
            ).fetchone()
        else:
            row = db.execute(
                """
                SELECT * FROM customer_simulations
                WHERE id = ? AND user_id = ? AND business_id = ? AND product_id IS NULL
                """,
                (simulation_id, user_id, business_id),
            ).fetchone()
    return _row_to_dict(row) if row else None
