from fastapi.testclient import TestClient


def test_check_post_finds_issues_and_improves_caption(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKETMIND_DB", str(tmp_path / "marketmind.db"))
    from backend.main import app
    with TestClient(app) as client:
        response = client.post("/check-post", json={"business_id": 1, "caption": "Visit our bakery. New cakes available."})
    assert response.status_code == 200
    data = response.json()
    assert "call to action" in " ".join(data["issues"]).lower()
    assert "Hyderabad" in data["improved_caption"]
    assert len(data["fixes"]) >= 2
