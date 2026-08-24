from __future__ import annotations

from fastapi.testclient import TestClient


def test_root_reports_service(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["service"] == "hackavc"


def test_health_reports_database_up(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "up"}


def test_items_start_empty(client: TestClient) -> None:
    response = client.get("/items")
    assert response.status_code == 200
    assert response.json() == []


def test_create_item_round_trips_through_the_database(client: TestClient) -> None:
    created = client.post("/items", json={"name": "Acme Corp"})
    assert created.status_code == 201
    body = created.json()
    assert body["name"] == "Acme Corp"
    assert body["id"] > 0
    assert body["created_at"]

    listed = client.get("/items")
    assert listed.status_code == 200
    assert [item["name"] for item in listed.json()] == ["Acme Corp"]


def test_create_item_rejects_blank_name(client: TestClient) -> None:
    assert client.post("/items", json={"name": ""}).status_code == 422
