import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parents[1]))


def test_health_reports_cloud_mode(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKETMIND_DB", str(tmp_path / "test.db"))
    from backend.main import app

    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["memory"] == "cloud"
    assert body["memory_cloud"]["connected"] is True
    assert body["llm"] in {"demo", "configured"}
