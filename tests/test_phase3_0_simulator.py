from __future__ import annotations

import json
import shutil
from pathlib import Path

from fastapi.testclient import TestClient

from backend import db, main, memory, simulator


def _setup_temp_db(monkeypatch, tmp_path: Path) -> Path:
    src = Path("backend/marketmind.db")
    dst = tmp_path / "marketmind_p30.db"
    shutil.copyfile(src, dst)
    monkeypatch.setenv("MARKETMIND_DB", str(dst))
    client = TestClient(main.app)
    client.post("/reset-demo")
    return dst


def _valid_ai_payload(count: int = 6) -> str:
    personas = [
        "Price-conscious customer",
        "Quality-conscious customer",
        "Practical customer",
        "First-time buyer",
        "Premium-product buyer",
        "Skeptical customer",
        "Convenience-focused customer",
    ][:count]
    return json.dumps(
        {
            "perspectives": [
                {
                    "persona_name": name,
                    "customer_mentality": f"{name} evaluates value and risk carefully.",
                    "positive_reactions": ["Clear local tailoring value"],
                    "negative_reactions": ["Price feels slightly high without samples"],
                    "missing_expectations": ["Transparent turnaround guarantee"],
                    "purchase_objections": ["Unsure about fit accuracy"],
                    "convincing_factors": ["Before/after photos and free alteration"],
                }
                for name in personas
            ],
            "consolidated": {
                "potential_strengths": ["Custom fit and local craftsmanship"],
                "potential_weaknesses": ["Unclear turnaround SLA"],
                "missing_features": ["Measurement guide and alteration policy"],
                "purchase_barriers": ["Fit anxiety for first-time buyers"],
                "selling_points": ["Bespoke embroidery with local trial"],
                "improvement_recommendations": ["Add 48-hour fitting guarantee"],
                "overall_assessment": "Strong local differentiation if fit confidence is addressed upfront.",
            },
        }
    )


def _sample_request(product_id: int | None = 1, business_id: int = 1) -> dict:
    return {
        "business_id": business_id,
        "product_id": product_id,
        "product_name": "Custom Bridal Blouse",
        "product_description": "Hand-embroidered silk bridal blouse with custom fitting.",
        "product_category": "Boutique Tailoring",
        "price": "₹3,500",
        "key_features": ["Hand embroidery", "Silk lining", "Custom fitting"],
        "target_audience": "Brides and festive shoppers",
        "target_market": "Hyderabad",
    }


def test_simulation_creation_and_single_hindsight_retain(monkeypatch, tmp_path: Path) -> None:
    _setup_temp_db(monkeypatch, tmp_path)
    retain_calls: list[dict] = []
    monkeypatch.setattr(simulator, "ai_chat", lambda messages, temperature=0.4: _valid_ai_payload(6))
    monkeypatch.setattr(
        simulator,
        "get_ai_config",
        lambda: {"provider": "OpenAI-compatible", "model": "gpt-4o-mini", "configured": True},
    )
    monkeypatch.setattr(
        memory.memory,
        "retain_for_scope",
        lambda b_id, p_id, content, **kw: retain_calls.append({"b": b_id, "p": p_id, "content": content, **kw}) or {"stored": True},
    )

    client = TestClient(main.app)
    res = client.post("/simulator/run", json=_sample_request())
    assert res.status_code == 201
    body = res.json()
    assert body["is_hypothetical"] is True
    assert "do not represent real customer feedback" in body["disclaimer"]
    assert len(body["perspectives"]) == 6
    assert body["consolidated"]["overall_assessment"]
    assert body["hindsight_status"] == "retained"
    # Hindsight must only be called once for consolidated learnings, never per perspective
    assert len(retain_calls) == 1


def test_structured_ai_response_validation(monkeypatch, tmp_path: Path) -> None:
    _setup_temp_db(monkeypatch, tmp_path)
    monkeypatch.setattr(memory.memory, "retain_for_scope", lambda *a, **kw: None)
    client = TestClient(main.app)

    # Fewer than 5 perspectives -> 422
    monkeypatch.setattr(simulator, "ai_chat", lambda messages, temperature=0.4: _valid_ai_payload(3))
    r_few = client.post("/simulator/run", json=_sample_request())
    assert r_few.status_code == 422

    # Non-JSON AI output -> 422
    monkeypatch.setattr(simulator, "ai_chat", lambda messages, temperature=0.4: "Not JSON at all")
    r_bad = client.post("/simulator/run", json=_sample_request())
    assert r_bad.status_code == 422

    # Missing input field -> 422
    bad_req = _sample_request()
    bad_req["product_name"] = "   "
    r_input = client.post("/simulator/run", json=bad_req)
    assert r_input.status_code == 422


def test_simulator_auth_ownership_and_history_isolation(monkeypatch, tmp_path: Path) -> None:
    _setup_temp_db(monkeypatch, tmp_path)
    monkeypatch.setenv("MARKETMIND_API_TOKENS", "tok-alice:alice,tok-bob:bob")
    monkeypatch.setattr(simulator, "ai_chat", lambda messages, temperature=0.4: _valid_ai_payload(5))
    monkeypatch.setattr(memory.memory, "retain_for_scope", lambda *a, **kw: None)

    with db.connect() as conn:
        cur = conn.execute(
            "INSERT INTO businesses (name, category, location, audience, products, price_range, goal, brand_tone) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("Biz Two", "Retail", "Hyderabad", "Shoppers", "Sarees", "Mid", "Sales", "Warm"),
        )
        biz2_id = cur.lastrowid
        cur_p = conn.execute("INSERT INTO products (business_id, name) VALUES (?, ?)", (biz2_id, "Silk Sarees"))
        biz2_prod_id = cur_p.lastrowid

    client = TestClient(main.app)

    # Unauthenticated blocked
    assert client.post("/simulator/run", json=_sample_request()).status_code == 401
    assert client.get("/simulator/history", params={"business_id": 1, "product_id": 1}).status_code == 401

    # Cross-business product ownership rejected with 403; missing business with 404
    assert client.post("/simulator/run", headers={"Authorization": "Bearer tok-alice"}, json=_sample_request(product_id=biz2_prod_id, business_id=1)).status_code == 403
    assert client.post("/simulator/run", headers={"Authorization": "Bearer tok-alice"}, json=_sample_request(product_id=1, business_id=999999)).status_code == 404

    # Alice creates simulation for product 1
    r_alice = client.post("/simulator/run", headers={"Authorization": "Bearer tok-alice"}, json=_sample_request(product_id=1, business_id=1))
    assert r_alice.status_code == 201
    sim_id = r_alice.json()["id"]

    # Alice sees it in product 1 history, NOT in product 2 history
    h_alice_p1 = client.get("/simulator/history", params={"business_id": 1, "product_id": 1}, headers={"Authorization": "Bearer tok-alice"}).json()["items"]
    h_alice_p2 = client.get("/simulator/history", params={"business_id": 1, "product_id": 2}, headers={"Authorization": "Bearer tok-alice"}).json()["items"]
    assert len(h_alice_p1) == 1
    assert len(h_alice_p2) == 0

    # Bob cannot see Alice's simulation in history or detail
    h_bob = client.get("/simulator/history", params={"business_id": 1, "product_id": 1}, headers={"Authorization": "Bearer tok-bob"}).json()["items"]
    assert len(h_bob) == 0
    assert client.get(f"/simulator/{sim_id}", params={"business_id": 1, "product_id": 1}, headers={"Authorization": "Bearer tok-bob"}).status_code == 404


def test_simulator_ai_provider_error_and_hindsight_failure_handling(monkeypatch, tmp_path: Path) -> None:
    _setup_temp_db(monkeypatch, tmp_path)
    client = TestClient(main.app)

    # AI provider error -> 502
    def fail_ai(*a, **kw):
        raise RuntimeError("AI provider request failed: timeout")

    monkeypatch.setattr(simulator, "ai_chat", fail_ai)
    r_err = client.post("/simulator/run", json=_sample_request())
    assert r_err.status_code == 502

    # Unconfigured AI provider -> 502
    monkeypatch.setattr(simulator, "ai_chat", lambda *a, **kw: None)
    r_unconf = client.post("/simulator/run", json=_sample_request())
    assert r_unconf.status_code == 502

    # Hindsight failure must be non-fatal and still persist simulation
    monkeypatch.setattr(simulator, "ai_chat", lambda messages, temperature=0.4: _valid_ai_payload(5))

    def fail_hindsight(*a, **kw):
        raise memory.HindsightError("Hindsight Cloud unavailable", status_code=503)

    monkeypatch.setattr(memory.memory, "retain_for_scope", fail_hindsight)
    r_ok = client.post("/simulator/run", json=_sample_request())
    assert r_ok.status_code == 201
    assert r_ok.json()["hindsight_status"] == "failed"
    assert len(r_ok.json()["perspectives"]) == 5
