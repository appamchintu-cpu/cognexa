from fastapi.testclient import TestClient


def test_business_can_create_and_list_products(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKETMIND_DB", str(tmp_path / "marketmind.db"))
    from backend.main import app

    with TestClient(app) as client:
        response = client.post("/business/1/products", json={
            "name": "Birthday Cakes",
            "description": "Custom celebration cakes",
            "category": "Cakes",
            "target_audience": "Families planning birthdays",
            "positioning": "Affordable custom cakes with cheerful local service",
            "marketing_goal": "Increase birthday cake orders",
            "target_geography": "Kukatpally, Hyderabad",
        })
        assert response.status_code == 201
        product = response.json()
        assert product["name"] == "Birthday Cakes"
        assert product["business_id"] == 1

        listed = client.get("/business/1/products")
        assert listed.status_code == 200
        assert listed.json()[0]["id"] == product["id"]


def test_product_scope_rejects_other_business(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKETMIND_DB", str(tmp_path / "marketmind.db"))
    from backend.main import app

    with TestClient(app) as client:
        product = client.post("/business/1/products", json={"name": "Cookies"}).json()
        response = client.get(f"/business/2/products/{product['id']}")
        assert response.status_code == 404
