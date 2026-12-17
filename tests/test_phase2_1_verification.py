from __future__ import annotations

import asyncio
import shutil
import threading
import time
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

from backend import assistant, db, main, memory, posts


def _setup_temp_db(monkeypatch, tmp_path: Path) -> Path:
    src = Path("backend/marketmind.db")
    dst = tmp_path / "marketmind_p21.db"
    shutil.copyfile(src, dst)
    monkeypatch.setenv("MARKETMIND_DB", str(dst))
    assistant.clear_assistant_cache()
    client = TestClient(main.app)
    client.post("/reset-demo")
    return dst


def test_hindsight_single_thread_executor_with_asyncio_to_thread(monkeypatch, tmp_path: Path) -> None:
    _setup_temp_db(monkeypatch, tmp_path)

    observed_threads: list[str] = []

    class FakeHindsight:
        def create_bank(self, bank_id: str, name: str, mission: str) -> None:
            observed_threads.append(threading.current_thread().name)

        def retain(self, **kwargs):
            observed_threads.append(threading.current_thread().name)
            time.sleep(0.01)

        def recall(self, **kwargs):
            observed_threads.append(threading.current_thread().name)
            time.sleep(0.01)
            return SimpleNamespace(results=[SimpleNamespace(text="Weekend reels perform well")])

        def reflect(self, **kwargs):
            observed_threads.append(threading.current_thread().name)
            time.sleep(0.01)
            return SimpleNamespace(text="Focus on weekend reels.")

    mem = memory.Memory()
    mem.api_key = "test-key"
    mem.mode_setting = "cloud"
    mem.url = "https://api.hindsight.ai"
    # Force _call_sdk to route through _executor even with fake client by naming class 'Hindsight'
    FakeHindsight.__name__ = "Hindsight"
    mem._client = FakeHindsight()

    async def run_concurrent():
        await asyncio.gather(
            asyncio.to_thread(mem.retain_for_scope, 1, 1, "Lesson A", user_id="u1"),
            asyncio.to_thread(mem.recall_for_scope, 1, 1, "What worked?", user_id="u1"),
            asyncio.to_thread(mem.reflect_for_scope, 1, 1, "Synthesize", user_id="u1"),
            asyncio.to_thread(mem.recall_for_scope, 1, 1, "Reels?", user_id="u1"),
        )

    asyncio.run(run_concurrent())
    mem.close()

    assert len(observed_threads) >= 5
    assert all(t.startswith("hindsight-cloud") for t in observed_threads)
    assert len(set(observed_threads)) == 1


def test_x_user_id_cannot_spoof_identity_or_bypass_auth(monkeypatch, tmp_path: Path) -> None:
    _setup_temp_db(monkeypatch, tmp_path)
    client = TestClient(main.app)

    # 1. Production mode without configured tokens fails closed (401)
    monkeypatch.setenv("MARKETMIND_ENV", "production")
    monkeypatch.delenv("MARKETMIND_API_TOKEN", raising=False)
    monkeypatch.delenv("MARKETMIND_API_TOKENS", raising=False)
    r_prod = client.post("/assistant", headers={"X-User-Id": "alice"}, json={"message": "How many posts do I have?", "business_id": 1, "product_id": 1})
    assert r_prod.status_code == 401

    # 2. Token-mapped auth: X-User-Id cannot override token-bound user identity
    monkeypatch.delenv("MARKETMIND_ENV", raising=False)
    monkeypatch.setenv("MARKETMIND_API_TOKENS", "tok-alice:alice,tok-bob:bob")

    # Missing Bearer token rejected on /assistant, /assistant/stream, /assistant/performance, /memory/activity
    assert client.post("/assistant", headers={"X-User-Id": "alice"}, json={"message": "How many posts do I have?", "business_id": 1, "product_id": 1}).status_code == 401
    assert client.post("/assistant/stream", headers={"X-User-Id": "alice"}, json={"message": "How many posts do I have?", "business_id": 1, "product_id": 1}).status_code == 401
    assert client.get("/assistant/performance", params={"business_id": 1, "product_id": 1}, headers={"X-User-Id": "alice"}).status_code == 401
    assert client.get("/memory/activity", params={"business_id": 1, "product_id": 1}, headers={"X-User-Id": "alice"}).status_code == 401

    # Alice sends request with spoofed X-User-Id: bob -> must record under 'alice' only
    before_bob = client.get("/assistant/performance", params={"business_id": 1, "product_id": 1}, headers={"Authorization": "Bearer tok-bob"}).json()["total_requests"]
    before_alice = client.get("/assistant/performance", params={"business_id": 1, "product_id": 1}, headers={"Authorization": "Bearer tok-alice"}).json()["total_requests"]

    res = client.post(
        "/assistant",
        headers={"Authorization": "Bearer tok-alice", "X-User-Id": "bob"},
        json={"message": "How many posts do I have?", "business_id": 1, "product_id": 1},
    )
    assert res.status_code == 200

    after_bob = client.get("/assistant/performance", params={"business_id": 1, "product_id": 1}, headers={"Authorization": "Bearer tok-bob"}).json()["total_requests"]
    after_alice = client.get("/assistant/performance", params={"business_id": 1, "product_id": 1}, headers={"Authorization": "Bearer tok-alice"}).json()["total_requests"]
    assert after_alice == before_alice + 1
    assert after_bob == before_bob


def test_ownership_checks_and_cache_isolation_across_users_businesses_products(monkeypatch, tmp_path: Path) -> None:
    _setup_temp_db(monkeypatch, tmp_path)
    monkeypatch.setenv("MARKETMIND_API_TOKENS", "tok-alice:alice,tok-bob:bob")
    monkeypatch.setattr(memory.memory, "retain_for_scope", lambda *a, **kw: None)
    monkeypatch.setattr(memory.memory, "retain", lambda *a, **kw: None)

    # Create a second business with its own product
    with db.connect() as conn:
        cur = conn.execute(
            "INSERT INTO businesses (name, category, location, audience, products, price_range, goal, brand_tone) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("Biz Two", "Cafe", "Hyderabad", "Students", "Coffee", "Mid", "Traffic", "Friendly"),
        )
        biz2_id = cur.lastrowid
        cur_p = conn.execute("INSERT INTO products (business_id, name) VALUES (?, ?)", (biz2_id, "Espresso"))
        biz2_prod_id = cur_p.lastrowid

    posts.add_post(biz2_id, {"product_id": biz2_prod_id, "date": "2026-12-10", "post_type": "Reel", "topic": "Coffee", "likes": 10, "comments": 2})

    client = TestClient(main.app)

    # Cross-business product ownership check must return 403
    bad_owner = client.post(
        "/assistant",
        headers={"Authorization": "Bearer tok-alice"},
        json={"message": "How many posts do I have?", "business_id": 1, "product_id": biz2_prod_id},
    )
    assert bad_owner.status_code == 403

    # Missing business must return 404
    missing_biz = client.post(
        "/assistant",
        headers={"Authorization": "Bearer tok-alice"},
        json={"message": "How many posts do I have?", "business_id": 999999, "product_id": 1},
    )
    assert missing_biz.status_code == 404

    # Cache isolation across users, businesses, and products
    r_alice_b1_p1 = client.post("/assistant", headers={"Authorization": "Bearer tok-alice"}, json={"message": "How many posts do I have?", "business_id": 1, "product_id": 1})
    r_bob_b1_p1 = client.post("/assistant", headers={"Authorization": "Bearer tok-bob"}, json={"message": "How many posts do I have?", "business_id": 1, "product_id": 1})
    r_alice_b1_p2 = client.post("/assistant", headers={"Authorization": "Bearer tok-alice"}, json={"message": "How many posts do I have?", "business_id": 1, "product_id": 2})
    r_alice_b2 = client.post("/assistant", headers={"Authorization": "Bearer tok-alice"}, json={"message": "How many posts do I have?", "business_id": biz2_id, "product_id": biz2_prod_id})

    assert r_alice_b1_p1.status_code == 200
    assert r_bob_b1_p1.status_code == 200
    assert r_alice_b1_p2.status_code == 200
    assert r_alice_b2.status_code == 200
    assert r_alice_b1_p1.json()["answer"] != r_alice_b1_p2.json()["answer"]
    assert r_alice_b1_p1.json()["answer"] != r_alice_b2.json()["answer"]
    assert r_bob_b1_p1.json()["request_id"] != r_alice_b1_p1.json()["request_id"]
