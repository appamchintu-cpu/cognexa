from fastapi.testclient import TestClient


def test_generate_post_reflects_sweet_corner_context(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKETMIND_DB", str(tmp_path / "marketmind.db"))
    monkeypatch.setenv("MOCK_LLM", "true")
    from backend.main import app

    with TestClient(app) as client:
        response = client.post("/generate-post", json={"business_id": 1, "topic": "weekend offer", "post_type": "reel"})

    assert response.status_code == 200
    body = response.json()
    assert {"caption", "post_type", "hashtags", "best_posting_time", "why_it_works"} <= body.keys()
    text = body["caption"] + body["why_it_works"]
    assert "Sweet Corner" in text
    assert "Kukatpally" in text or "Hyderabad" in text
    assert "#Kukatpally" in body["hashtags"]
    assert body["post_type"] == "reel"
