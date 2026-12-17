import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))


def test_default_business_is_seeded_and_retrievable(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKETMIND_DB", str(tmp_path / "marketmind.db"))
    from backend.main import app
    from fastapi.testclient import TestClient

    with TestClient(app) as client:
        response = client.get("/business/1")
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Sweet Corner"
    assert body["location"] == "Kukatpally, Hyderabad"
    assert body["category"] == "Bakery"


def test_business_update_is_persisted_and_retained(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKETMIND_DB", str(tmp_path / "marketmind.db"))
    from backend.main import app
    from fastapi.testclient import TestClient

    payload = {"name": "Sweet Corner", "category": "Bakery", "location": "Madhapur, Hyderabad", "audience": "students", "products": "cakes", "price_range": "affordable", "goal": "more orders", "brand_tone": "friendly"}
    with TestClient(app) as client:
        response = client.put("/business/1", json=payload)
        assert response.status_code == 200
        assert client.get("/business/1").json()["location"] == "Madhapur, Hyderabad"
