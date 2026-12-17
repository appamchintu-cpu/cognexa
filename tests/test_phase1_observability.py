import json
import sqlite3
from types import SimpleNamespace

from fastapi.testclient import TestClient

from backend import assistant, observability
from backend.db import path as db_path
from backend.main import app
from backend.memory import HindsightError, memory

client = TestClient(app)


def _seed_two_products_and_business() -> tuple[int, int, int]:
    resp = client.post(
        "/business",
        json={
            "name": "Other Studio",
            "category": "Bakery",
            "location": "Pune",
            "products": "Cakes",
            "price_range": "mid-range",
            "audience": "Locals",
            "goal": "Orders",
            "brand_tone": "warm",
        },
    )
    assert resp.status_code == 201, resp.text
    b2 = resp.json()["id"]
    p1 = client.get("/business/1/products").json()[0]["id"]
    p2_resp = client.post("/business/1/products", json={"name": "Bridal Blouses"}).json()
    p2 = p2_resp.get("id") or p2_resp["product"]["id"]
    return p1, p2, b2


def test_execution_log_creation_and_fast_path(monkeypatch):
    p1, _, _ = _seed_two_products_and_business()
    client.post(
        "/posts",
        json={"business_id": 1, "product_id": p1, "post_type": "reel", "topic": "Aari work", "likes": 120, "comments": 15, "date": "2026-12-10"},
    )
    res = client.post("/assistant", json={"business_id": 1, "product_id": p1, "message": "How many posts do I have?", "history": []})
    assert res.status_code == 200
    body = res.json()
    assert body.get("request_id")
    assert body["intent"] == "social_analytics"
    assert "logged post(s)" in body["answer"]

    perf = client.get("/assistant/performance", params={"business_id": 1, "product_id": p1})
    assert perf.status_code == 200
    data = perf.json()
    assert data["total_requests"] >= 1
    assert data["recent_requests"][0]["request_id"] == body["request_id"]
    assert data["recent_requests"][0]["llm_call_count"] == 0


def test_sse_stream_tracing_and_non_fastpath(monkeypatch):
    p1, _, _ = _seed_two_products_and_business()
    monkeypatch.setattr(assistant, "ai_chat", lambda messages: "Mocked AI answer.")

    with client.stream(
        "POST",
        "/assistant/stream",
        json={"business_id": 1, "product_id": p1, "message": "Give me a weekend content idea", "history": []},
    ) as resp:
        assert resp.status_code == 200
        events = []
        for line in resp.iter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))

    done_events = [e for e in events if e.get("type") == "done"]
    assert len(done_events) == 1
    req_id = done_events[0].get("request_id")
    assert req_id
    assert done_events[0]["data"]["answer"] == "Mocked AI answer."

    perf = client.get("/assistant/performance", params={"business_id": 1, "product_id": p1}).json()
    assert any(r["request_id"] == req_id and r["llm_call_count"] == 1 for r in perf["recent_requests"])


def test_memory_activity_logging_and_failures(monkeypatch):
    p1, _, _ = _seed_two_products_and_business()

    class FakeClient:
        def retain(self, **kwargs):
            return SimpleNamespace(ok=True)

        def recall(self, **kwargs):
            return SimpleNamespace(results=[SimpleNamespace(text="m1"), SimpleNamespace(text="m2")])

        def reflect(self, **kwargs):
            return SimpleNamespace(text="Past campaigns favored reels.")

    monkeypatch.setattr(memory, "_call_sdk", lambda fn: fn(FakeClient()))
    memory.retain_for_scope(1, p1, "Test fact")
    memory.recall_for_scope(1, p1, "Test query")
    memory.reflect_for_scope(1, p1, "Test reflect")

    def boom(_fn):
        raise HindsightError("Hindsight down", status=503, code="hindsight_unavailable")

    monkeypatch.setattr(memory, "_call_sdk", boom)
    try:
        memory.recall_for_scope(1, p1, "Fail query")
    except HindsightError:
        pass

    act = client.get("/memory/activity", params={"business_id": 1, "product_id": p1, "limit": 10}).json()
    labels = [item["label"] for item in act["items"]]
    assert "Memory saved" in labels
    assert "Memory retrieved" in labels
    assert "Reflection performed" in labels
    assert "Failed operation" in labels
    recalled = next(i for i in act["items"] if i["operation"] == "recall" and i["status"] == "success")
    assert recalled["memories_retrieved_count"] == 2
    failed = next(i for i in act["items"] if i["status"] == "failed")
    assert failed["error_category"] == "hindsight_unavailable"


def test_logging_failure_never_breaks_assistant_or_memory(monkeypatch):
    p1, _, _ = _seed_two_products_and_business()
    monkeypatch.setattr(assistant, "ai_chat", lambda messages: "Resilient answer.")

    def fail_obs(*args, **kwargs):
        raise sqlite3.OperationalError("disk full")

    # Break observability writes only
    monkeypatch.setattr(observability, "ensure_observability_tables", fail_obs)

    res = client.post("/assistant", json={"business_id": 1, "product_id": p1, "message": "Hello there", "history": []})
    assert res.status_code == 200
    assert res.json()["answer"] == "Resilient answer."

    class FakeClient:
        def retain(self, **kwargs):
            return SimpleNamespace(ok=True)

    monkeypatch.setattr(memory, "_call_sdk", lambda fn: fn(FakeClient()))
    out = memory.retain_for_scope(1, p1, "Still works")
    assert out["stored"] is True


def test_product_and_business_isolation_and_pagination(monkeypatch):
    p1, p2, b2 = _seed_two_products_and_business()
    monkeypatch.setattr(assistant, "ai_chat", lambda messages: "Scoped answer.")

    before_p1 = client.get("/assistant/performance", params={"business_id": 1, "product_id": p1}).json()["total_requests"]
    for i in range(3):
        client.post("/assistant", json={"business_id": 1, "product_id": p1, "message": f"Q{i}", "history": []})
    client.post("/assistant", json={"business_id": 1, "product_id": p2, "message": "P2 query", "history": []})
    client.post("/assistant", json={"business_id": b2, "product_id": None, "message": "B2 query", "history": []})

    perf_p1 = client.get("/assistant/performance", params={"business_id": 1, "product_id": p1}).json()
    perf_p2 = client.get("/assistant/performance", params={"business_id": 1, "product_id": p2}).json()
    perf_b2 = client.get("/assistant/performance", params={"business_id": b2}).json()
    assert perf_p1["total_requests"] == before_p1 + 3
    assert perf_p2["total_requests"] == 1
    assert perf_b2["total_requests"] == 1

    before_mem_p1 = client.get("/memory/activity", params={"business_id": 1, "product_id": p1, "limit": 2, "offset": 0}).json()["total"]
    # Memory activity pagination & product isolation
    for idx in range(5):
        observability.log_memory_activity(
            user_id="default",
            business_id=1,
            product_id=p1,
            bank_id="bank-p1",
            operation="recall",
            status="success",
            duration_ms=10.0 + idx,
            memories_retrieved_count=1,
        )
    observability.log_memory_activity(
        user_id="default",
        business_id=1,
        product_id=p2,
        bank_id="bank-p2",
        operation="retain",
        status="success",
        duration_ms=12.0,
    )

    page1 = client.get("/memory/activity", params={"business_id": 1, "product_id": p1, "limit": 2, "offset": 0}).json()
    page2 = client.get("/memory/activity", params={"business_id": 1, "product_id": p1, "limit": 2, "offset": 2}).json()
    assert page1["total"] == before_mem_p1 + 5
    assert len(page1["items"]) == 2
    assert page1["has_more"] is True
    assert len(page2["items"]) == 2
    assert page1["items"][0]["id"] != page2["items"][0]["id"]


def test_auth_protection_and_user_isolation(monkeypatch):
    p1, _, _ = _seed_two_products_and_business()
    monkeypatch.setattr(assistant, "ai_chat", lambda messages: "User scoped.")

    before_alice = client.get("/assistant/performance", params={"business_id": 1, "product_id": p1}, headers={"X-User-Id": "alice"}).json()["total_requests"]
    before_bob = client.get("/assistant/performance", params={"business_id": 1, "product_id": p1}, headers={"X-User-Id": "bob"}).json()["total_requests"]

    client.post(
        "/assistant",
        headers={"X-User-Id": "alice"},
        json={"business_id": 1, "product_id": p1, "message": "Alice query", "history": []},
    )
    client.post(
        "/assistant",
        headers={"X-User-Id": "bob"},
        json={"business_id": 1, "product_id": p1, "message": "Bob query", "history": []},
    )

    alice_perf = client.get("/assistant/performance", params={"business_id": 1, "product_id": p1}, headers={"X-User-Id": "alice"}).json()
    bob_perf = client.get("/assistant/performance", params={"business_id": 1, "product_id": p1}, headers={"X-User-Id": "bob"}).json()
    assert alice_perf["total_requests"] == before_alice + 1
    assert bob_perf["total_requests"] == before_bob + 1

    monkeypatch.setenv("MARKETMIND_API_TOKEN", "secret-token-123")
    unauth = client.get("/assistant/performance", params={"business_id": 1, "product_id": p1})
    assert unauth.status_code == 401
    unauth_mem = client.get("/memory/activity", params={"business_id": 1, "product_id": p1})
    assert unauth_mem.status_code == 401
    authed = client.get(
        "/assistant/performance",
        params={"business_id": 1, "product_id": p1},
        headers={"Authorization": "Bearer secret-token-123", "X-User-Id": "alice"},
    )
    assert authed.status_code == 200
