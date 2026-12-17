from fastapi.testclient import TestClient


def test_creator_discovery_returns_public_reasons_and_dismissal_excludes(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKETMIND_DB", str(tmp_path / "marketmind.db"))
    from backend.main import app

    with TestClient(app) as client:
        first = client.post("/creators/discover", json={"business_id": 1})
        assert first.status_code == 200
        creators = first.json()["creators"]
        assert len(creators) >= 4
        assert all(item["public_link"] and item["reason"] and item["relevance_score"] for item in creators)
        dismissed = client.post(f"/creators/{creators[0]['id']}/dismiss", json={"business_id": 1})
        second = client.post("/creators/discover", json={"business_id": 1})

    assert dismissed.status_code == 200
    assert all(item["id"] != creators[0]["id"] for item in second.json()["creators"])
