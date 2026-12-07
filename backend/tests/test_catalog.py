"""API tests for the reference-data endpoints (SPEC 2, 7)."""

from __future__ import annotations

from tests.conftest import FakeTMDB


from tests.conftest import discover_result

_GENRES = [{"id": 28, "name": "Action"}, {"id": 53, "name": "Thriller"}]


def test_languages_lists_all_supported_in_order(make_api):
    client = make_api(FakeTMDB())
    langs = client.get("/languages").json()

    assert len(langs) == 15  # the SPEC 2 fixed list
    assert langs[0] == {"code": "en", "name": "English"}  # order preserved
    codes = [entry["code"] for entry in langs]
    assert "gu" in codes and "pa" in codes  # regional languages present


def test_genres_fetches_and_caches(make_api):
    client = make_api(FakeTMDB(genres=_GENRES))
    genres = client.get("/genres").json()
    assert genres == [{"id": 28, "name": "Action"}, {"id": 53, "name": "Thriller"}]


def test_genres_repairs_deck_builder_placeholder_names(make_api):
    """Building a session inserts placeholder genre names ('TMDB genre 53') to
    satisfy the movie_genres FK. GET /genres must overwrite them with the real
    TMDB names."""
    client = make_api(FakeTMDB(
        pages={("en", 1): [discover_result(900, (53,), 7.0)]},
        genres=_GENRES,
    ))
    client.post("/sessions", json={"user_ids": [1, 2], "languages": ["en"], "genre_ids": [53]})

    genres = {g["id"]: g["name"] for g in client.get("/genres").json()}
    assert genres[53] == "Thriller"  # placeholder replaced with the real name
