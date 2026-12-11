"""API tests for POST /users (SPEC 7)."""

from __future__ import annotations

from tests.conftest import FakeTMDB


def test_create_new_user_returns_201(make_api):
    client = make_api(FakeTMDB())
    response = client.post("/users", json={"name": "Cy"})
    assert response.status_code == 201
    body = response.json()
    # The stored name is normalised to lowercase, even though "Cy" was sent.
    assert body["name"] == "cy" and isinstance(body["id"], int)


def test_same_name_different_casing_is_one_user(make_api):
    """The core dedup rule: "Kashish", "KASHISH" and "  kashish  " are the same
    person. The first creates the user (201); the rest return it (200) with the
    same id, because the name is normalised before the lookup."""
    client = make_api(FakeTMDB())

    first = client.post("/users", json={"name": "Kashish"})
    assert first.status_code == 201
    user_id = first.json()["id"]

    for variant in ("KASHISH", "kashish", "  Kashish  "):
        again = client.post("/users", json={"name": variant})
        assert again.status_code == 200
        assert again.json() == {"id": user_id, "name": "kashish"}


def test_name_is_trimmed_and_lowercased(make_api):
    client = make_api(FakeTMDB())
    body = client.post("/users", json={"name": "  Mia  "}).json()
    assert body["name"] == "mia"


def test_empty_name_is_422(make_api):
    client = make_api(FakeTMDB())
    assert client.post("/users", json={"name": "   "}).status_code == 422
