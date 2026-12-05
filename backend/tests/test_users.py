"""API tests for POST /users (SPEC 7)."""

from __future__ import annotations

from tests.conftest import FakeTMDB


def test_create_new_user_returns_201(make_api):
    client = make_api(FakeTMDB())
    response = client.post("/users", json={"name": "Cy"})
    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Cy" and isinstance(body["id"], int)


def test_existing_name_returns_same_user_200(make_api):
    """The fixture seeds 'Ada' as id 1; asking for 'Ada' returns that user."""
    client = make_api(FakeTMDB())
    response = client.post("/users", json={"name": "Ada"})
    assert response.status_code == 200
    assert response.json() == {"id": 1, "name": "Ada"}


def test_name_is_trimmed(make_api):
    client = make_api(FakeTMDB())
    assert client.post("/users", json={"name": "  Ada  "}).json()["id"] == 1


def test_empty_name_is_422(make_api):
    client = make_api(FakeTMDB())
    assert client.post("/users", json={"name": "   "}).status_code == 422
