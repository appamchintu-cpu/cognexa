from fastapi.testclient import TestClient


def test_campaign_references_performance_learning(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKETMIND_DB", str(tmp_path / "marketmind.db"))
    from backend.main import app

    with TestClient(app) as client:
        client.post("/posts", json={"business_id": 1, "post_type": "reel", "topic": "cake offer", "likes": 80, "comments": 20, "date": "2026-12-15"})
        client.post("/posts", json={"business_id": 1, "post_type": "image", "topic": "product image", "likes": 10, "comments": 2, "date": "2026-12-14"})
        client.post("/analyze", json={"business_id": 1})
        response = client.post("/generate-campaign", json={"business_id": 1})

    assert response.status_code == 200
    assert len(response.json()["days"]) == 7
    assert "cake offer" in response.json()["learning_reference"].lower()
    assert response.json()["days"][0]["post_type"]


def test_campaign_tone_changes_with_profile(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKETMIND_DB", str(tmp_path / "marketmind.db"))
    from backend.main import app

    with TestClient(app) as client:
        friendly = client.post("/generate-campaign", json={"business_id": 1}).json()
        profile = client.get("/business/1").json()
        profile["brand_tone"] = "premium, professional"
        client.put("/business/1", json=profile)
        premium = client.post("/generate-campaign", json={"business_id": 1}).json()

    assert friendly["days"] != premium["days"]
    assert "premium" in premium["tone"]
