from fastapi.testclient import TestClient


def test_recommendations_can_be_rated_and_learning_updates_strategy(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKETMIND_DB", str(tmp_path / "marketmind.db"))
    from backend.main import app

    with TestClient(app) as client:
        generated = client.post("/generate-post", json={"business_id": 1, "topic": "student weekend offer", "post_type": "reel"})
        recommendation_id = generated.json()["recommendation_id"]
        accepted = client.post(f"/recommendations/{recommendation_id}/status", json={"status": "published"})
        post = client.post("/posts", json={"business_id": 1, "post_type": "reel", "topic": "student weekend offer", "likes": 100, "comments": 20, "date": "2026-12-16"}).json()
        linked = client.post(f"/recommendations/{recommendation_id}/link", json={"linked_post_id": post["id"]})
        learned = client.post("/learn", json={"business_id": 1})
        campaign = client.post("/generate-campaign", json={"business_id": 1})

    assert accepted.status_code == 200
    assert linked.status_code == 200
    assert learned.status_code == 200
    assert learned.json()["lessons"]
    assert "lesson" in campaign.json()["learning_reference"].lower()


def test_recommendation_reject_works(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKETMIND_DB", str(tmp_path / "marketmind.db"))
    from backend.main import app
    with TestClient(app) as client:
        result = client.post("/generate-post", json={"business_id": 1}).json()
        response = client.post(f"/recommendations/{result['recommendation_id']}/status", json={"status": "rejected"})
    assert response.status_code == 200
    assert response.json()["status"] == "rejected"
