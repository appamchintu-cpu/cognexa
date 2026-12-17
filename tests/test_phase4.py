import io

from fastapi.testclient import TestClient


def test_create_and_list_posts(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKETMIND_DB", str(tmp_path / "marketmind.db"))
    from backend.main import app

    with TestClient(app) as client:
        created = client.post("/posts", json={"business_id": 1, "post_type": "reel", "topic": "cake offer", "likes": 42, "comments": 8, "date": "2026-12-15"})
        listed = client.get("/posts", params={"business_id": 1})

    assert created.status_code == 201
    assert created.json()["engagement"] == 50
    assert listed.status_code == 200
    assert any(post["topic"] == "cake offer" for post in listed.json())


def test_csv_import_normalizes_posts(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKETMIND_DB", str(tmp_path / "marketmind.db"))
    from backend.main import app
    csv = "post_type,topic,likes,comments,date\nimage,cookies,10,2,2026-12-14\nreel,student offer,30,6,2026-12-13\n"

    with TestClient(app) as client:
        response = client.post("/posts/import-csv?business_id=1", content=csv, headers={"content-type": "text/csv"})

    assert response.status_code == 200
    assert response.json()["imported"] == 2


def test_csv_import_rejects_missing_columns(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKETMIND_DB", str(tmp_path / "marketmind.db"))
    from backend.main import app
    csv = "post_type,topic,date\nreel,cake offer,2026-12-14\n"

    with TestClient(app) as client:
        response = client.post("/posts/import-csv?business_id=1", content=csv, headers={"content-type": "text/csv"})

    assert response.status_code == 400
    assert "likes" in response.json()["detail"]
    assert "comments" in response.json()["detail"]


def test_csv_import_rejects_invalid_row_values(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKETMIND_DB", str(tmp_path / "marketmind.db"))
    from backend.main import app
    bad_likes = "post_type,topic,likes,comments,date\nreel,cake offer,abc,2,2026-12-14\n"
    bad_date = "post_type,topic,likes,comments,date\nreel,cake offer,10,2,12/14/2026\n"

    with TestClient(app) as client:
        r1 = client.post("/posts/import-csv?business_id=1", content=bad_likes, headers={"content-type": "text/csv"})
        r2 = client.post("/posts/import-csv?business_id=1", content=bad_date, headers={"content-type": "text/csv"})

    assert r1.status_code == 400
    assert "Row 2" in r1.json()["detail"]
    assert "likes" in r1.json()["detail"]
    assert r2.status_code == 400
    assert "Row 2" in r2.json()["detail"]
    assert "date" in r2.json()["detail"]


def test_csv_import_rejects_empty_body_or_header_only(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKETMIND_DB", str(tmp_path / "marketmind.db"))
    from backend.main import app

    with TestClient(app) as client:
        r_empty = client.post("/posts/import-csv?business_id=1", content="   ", headers={"content-type": "text/csv"})
        r_header = client.post("/posts/import-csv?business_id=1", content="post_type,topic,likes,comments,date\n", headers={"content-type": "text/csv"})

    assert r_empty.status_code == 400
    assert r_header.status_code == 400
