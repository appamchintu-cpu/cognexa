from fastapi.testclient import TestClient


def test_competitor_discovery_and_research_have_sources(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKETMIND_DB", str(tmp_path / "marketmind.db"))
    monkeypatch.setenv("MOCK_LLM", "true")
    from backend.main import app

    with TestClient(app) as client:
        discovered = client.post("/competitors/discover", json={"business_id": 1})
        assert discovered.status_code == 200
        competitors = discovered.json()["competitors"]
        assert len(competitors) >= 3
        assert all(item["source_url"] for item in competitors)
        created = client.post("/competitors", json={"business_id": 1, "name": "Test Bakehouse", "location": "Kukatpally", "price_range": "affordable", "source_url": "sample://manual"})
        assert created.status_code == 201
        research = client.post(f"/competitors/{created.json()['id']}/research")
        assert research.status_code == 200
        assert len(research.json()["suggestions"]) == 3
        assert research.json()["source_url"]


def test_competitor_remove_excludes_it(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKETMIND_DB", str(tmp_path / "marketmind.db"))
    from backend.main import app

    with TestClient(app) as client:
        created = client.post("/competitors", json={"business_id": 1, "name": "Remove Me", "location": "Hyderabad", "price_range": "unknown", "source_url": "sample://manual"}).json()
        removed = client.delete(f"/competitors/{created['id']}")
        listed = client.get("/competitors", params={"business_id": 1})

    assert removed.status_code == 204
    assert all(item["id"] != created["id"] for item in listed.json())
