"""Comprehensive tests for Hindsight Cloud migration (Phase 8)."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.memory import HindsightError, Memory


def _init_db(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKETMIND_DB", str(tmp_path / "cloud_test.db"))
    from backend.db import ensure_default

    ensure_default()


def test_1_cloud_api_connection_and_health(tmp_path, monkeypatch):
    _init_db(tmp_path, monkeypatch)
    from backend.main import app

    with TestClient(app) as client:
        res = client.get("/memory/health")
    assert res.status_code == 200
    body = res.json()
    assert body["provider"] == "hindsight-cloud"
    assert body["mode"] == "cloud"
    assert body["connected"] is True


def test_2_api_key_validation_and_startup_config(tmp_path, monkeypatch):
    _init_db(tmp_path, monkeypatch)
    monkeypatch.setenv("HINDSIGHT_API_KEY", "")
    monkeypatch.setenv("HINDSIGHT_API_URL", "https://api.hindsight.ai")
    monkeypatch.setenv("HINDSIGHT_MODE", "cloud")
    mem = Memory()
    with pytest.raises(HindsightError) as exc:
        mem.validate_config()
    assert exc.value.code == "hindsight_not_configured"

    monkeypatch.setenv("HINDSIGHT_API_URL", "http://localhost:8888")
    monkeypatch.setenv("HINDSIGHT_API_KEY", "k")
    mem2 = Memory()
    with pytest.raises(HindsightError) as exc2:
        mem2.validate_config()
    assert exc2.value.code == "hindsight_invalid_url"


def test_3_4_5_6_bank_creation_retain_recall_reflect(tmp_path, monkeypatch, mock_hindsight_cloud):
    _init_db(tmp_path, monkeypatch)
    from backend.memory import memory

    rec = memory.resolve_bank(business_id=1, product_id=None)
    assert rec["bank_id"] in mock_hindsight_cloud.banks

    r1 = memory.retain_for_scope(1, None, "Reels about bridal blouses got 3x saves.")
    assert r1["mode"] == "cloud"
    assert r1["stored"] is True

    r2 = memory.recall_for_scope(1, None, "bridal blouses saves")
    assert r2["mode"] == "cloud"
    assert any("bridal blouses" in item["text"] for item in r2["results"])

    r3 = memory.reflect_for_scope(1, None, "What worked in past posts?")
    assert r3["mode"] == "cloud"
    assert "bridal blouses" in r3["text"]


def test_7_8_product_switching_and_business_isolation(tmp_path, monkeypatch):
    _init_db(tmp_path, monkeypatch)
    from backend.main import app
    from backend.memory import memory

    with TestClient(app) as client:
        p1 = client.post("/business/1/products", json={"name": "Cakes"}).json()
        p2 = client.post("/business/1/products", json={"name": "Blouses"}).json()
        b2 = client.post("/business", json={
            "name": "Other Shop",
            "category": "Retail",
            "location": "Pune",
            "audience": "Locals",
            "products": "Gifts",
            "price_range": "mid-range",
            "brand_tone": "warm",
            "goal": "Sales",
        }).json()

        memory.retain_for_scope(1, p1["id"], "CAKE_ONLY_INSIGHT")
        memory.retain_for_scope(1, p2["id"], "BLOUSE_ONLY_INSIGHT")
        memory.retain_for_scope(b2["id"], None, "OTHER_BUSINESS_SECRET")

        rec_p1 = memory.recall_for_scope(1, p1["id"], "INSIGHT")["results"]
        assert any("CAKE_ONLY_INSIGHT" in r["text"] for r in rec_p1)
        assert all("BLOUSE_ONLY_INSIGHT" not in r["text"] for r in rec_p1)
        assert all("OTHER_BUSINESS_SECRET" not in r["text"] for r in rec_p1)


def test_9_unauthorized_bank_access_rejected(tmp_path, monkeypatch):
    _init_db(tmp_path, monkeypatch)
    from backend.main import app
    from backend.memory import memory

    with TestClient(app) as client:
        p1 = client.post("/business/1/products", json={"name": "Cakes"}).json()
        b2 = client.post("/business", json={
            "name": "Other Shop",
            "category": "Retail",
            "location": "Pune",
            "audience": "Locals",
            "products": "Gifts",
            "price_range": "mid-range",
            "brand_tone": "warm",
            "goal": "Sales",
        }).json()

        # Cross-business product access rejected
        res = client.post("/memory/recall", json={"business_id": b2["id"], "product_id": p1["id"], "query": "cakes"})
        assert res.status_code == 403

    # Arbitrary bank names rejected
    with pytest.raises(HindsightError) as exc:
        memory.retain("arbitrary-custom-bank", "should fail")
    assert exc.value.code == "unauthorized_bank"


def test_10_11_12_cloud_outage_credits_and_no_local_fallback(tmp_path, monkeypatch, mock_hindsight_cloud):
    _init_db(tmp_path, monkeypatch)
    from backend.memory import memory

    def fail_credits(*args, **kwargs):
        raise RuntimeError("402 Payment Required: insufficient credits")

    monkeypatch.setattr(mock_hindsight_cloud, "retain", fail_credits)
    with pytest.raises(HindsightError) as exc:
        memory.retain_for_scope(1, None, "test")
    assert exc.value.code == "hindsight_insufficient_credits"
    assert exc.value.status_code == 402

    def fail_outage(*args, **kwargs):
        raise TimeoutError("Request timed out")

    monkeypatch.setattr(mock_hindsight_cloud, "recall", fail_outage)
    with pytest.raises(HindsightError) as exc2:
        memory.recall_for_scope(1, None, "test")
    assert exc2.value.code == "hindsight_timeout"


def test_13_restart_persistence_of_bank_registry(tmp_path, monkeypatch, mock_hindsight_cloud):
    _init_db(tmp_path, monkeypatch)
    from backend.memory import memory

    first = memory.resolve_bank(business_id=1, product_id=None)

    # Simulate restart with fresh Memory instance pointing to same SQLite registry
    mem2 = Memory()
    mem2._client = mock_hindsight_cloud
    second = mem2.resolve_bank(business_id=1, product_id=None)
    assert second["bank_id"] == first["bank_id"]
