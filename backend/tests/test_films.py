"""API tests for the lazy detail fetch GET /sessions/{id}/films/{tmdb_id}
(SPEC 5, 9).

The FakeTMDB records every detail() call, which lets us prove both that building
a session fetches NO detail, and that a film's detail is fetched exactly once and
then served from cache.
"""

from __future__ import annotations

from tests.conftest import FakeTMDB, discover_result

_PAGES = {("en", 1): [
    discover_result(101, (53,), 7.0),
    discover_result(102, (53,), 6.5),
]}
_DETAILS = {
    101: {"tmdb_id": 101, "runtime": 118, "trailer_key": "dQw4w9WgXcQ", "keywords": [
        {"id": 9, "name": "heist"}, {"id": 7, "name": "revenge"}]},
}


def _new_session(client) -> int:
    body = {"user_ids": [1, 2], "languages": ["en"], "genre_ids": [53]}
    return client.post("/sessions", json=body).json()["session_id"]


def test_session_creation_triggers_no_detail_calls(make_api):
    """SPEC 5: a deck must not fetch detail for its films at creation time."""
    fake = FakeTMDB(pages=_PAGES, details=_DETAILS)
    client = make_api(fake)
    _new_session(client)
    assert fake.detail_calls == []  # zero detail fetches during build


def test_detail_fetched_once_then_cached(make_api):
    """First GET fetches and caches; a second GET serves from cache (no 2nd
    TMDB call)."""
    fake = FakeTMDB(pages=_PAGES, details=_DETAILS)
    client = make_api(fake)
    sid = _new_session(client)

    first = client.get(f"/sessions/{sid}/films/101")
    assert first.status_code == 200
    body = first.json()
    assert body["runtime"] == 118
    # Ordered by keyword id (7, 9); now {id, name} so the UI can browse by id.
    assert body["keywords"] == [
        {"id": 7, "name": "revenge"},
        {"id": 9, "name": "heist"},
    ]
    assert body["trailer_key"] == "dQw4w9WgXcQ"  # cached from the detail fetch
    assert fake.detail_calls == [101]

    second = client.get(f"/sessions/{sid}/films/101")
    assert second.status_code == 200
    assert fake.detail_calls == [101]  # still one call -> served from cache


def test_unknown_film_from_tmdb_is_404_and_not_cached(make_api):
    """SPEC 9: TMDB has no detail -> 404, and the negative is NOT cached, so a
    later call tries TMDB again (two calls, not one)."""
    fake = FakeTMDB(pages=_PAGES, details={})  # 101 has no detail entry
    client = make_api(fake)
    sid = _new_session(client)

    assert client.get(f"/sessions/{sid}/films/101").status_code == 404
    assert client.get(f"/sessions/{sid}/films/101").status_code == 404
    assert fake.detail_calls == [101, 101]  # retried -> negative not cached


def test_film_not_in_deck_is_404(make_api):
    fake = FakeTMDB(pages=_PAGES, details=_DETAILS)
    client = make_api(fake)
    sid = _new_session(client)
    assert client.get(f"/sessions/{sid}/films/424242").status_code == 404


def test_film_unknown_session_is_404(make_api):
    client = make_api(FakeTMDB(pages=_PAGES, details=_DETAILS))
    assert client.get("/sessions/9999/films/101").status_code == 404
