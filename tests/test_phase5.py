from fastapi.testclient import TestClient


def test_analyze_computes_seed_pattern(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKETMIND_DB", str(tmp_path / "marketmind.db"))
    from backend.main import app

    with TestClient(app) as client:
        client.post("/posts", json={"business_id": 1, "post_type": "reel", "topic": "cake offer", "likes": 80, "comments": 20, "date": "2026-12-15"})
        client.post("/posts", json={"business_id": 1, "post_type": "image", "topic": "product image", "likes": 10, "comments": 2, "date": "2026-12-14"})
        response = client.post("/analyze", json={"business_id": 1})

    assert response.status_code == 200
    data = response.json()
    assert data["post_count"] == 2
    assert data["best_post_type"]["name"] == "reel"
    assert data["best_topic"]["name"] == "cake offer"
    assert "reel" in data["summary"].lower()
    assert "cake offer" in data["summary"].lower()


def test_analyze_empty_business_returns_helpful_result(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKETMIND_DB", str(tmp_path / "marketmind.db"))
    from backend.main import app

    with TestClient(app) as client:
        response = client.post("/analyze", json={"business_id": 1})

    assert response.status_code == 200
    assert response.json()["post_count"] == 0
    assert response.json()["summary"]
