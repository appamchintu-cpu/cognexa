from fastapi.testclient import TestClient


def test_trends_are_sourced_and_actionable(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKETMIND_DB", str(tmp_path / "marketmind.db"))
    monkeypatch.setenv("MOCK_LLM", "true")
    from backend.main import app

    with TestClient(app) as client:
        response = client.post("/trends", json={"business_id": 1})

    assert response.status_code == 200
    trends = response.json()["trends"]
    assert len(trends) >= 5
    assert all(item["source_url"] and item["suggested_action"] for item in trends)
    assert all(item["source_date"] for item in trends)
