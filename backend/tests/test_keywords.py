"""Keyword search + browse endpoints and the genres-or-keywords session rule.

Everything is mocked through FakeTMDB, so no API key is needed (SPEC section 9).
"""

from tests.conftest import FakeTMDB, discover_result


def test_keyword_search_maps_results(make_api):
    """GET /keywords/search returns TMDB's keyword matches as {id, name}."""
    fake = FakeTMDB(
        keywords=[{"id": 12377, "name": "zombie"}, {"id": 999, "name": "zombie apocalypse"}]
    )
    client = make_api(fake)

    res = client.get("/keywords/search", params={"q": "zombie"})

    assert res.status_code == 200
    assert res.json() == [
        {"id": 12377, "name": "zombie"},
        {"id": 999, "name": "zombie apocalypse"},
    ]


def test_blank_query_returns_empty_without_calling_tmdb(make_api):
    """A blank query short-circuits to [] and must not hit TMDB."""

    class Boom(FakeTMDB):
        def search_keywords(self, query):
            raise AssertionError("TMDB must not be called for a blank query")

    client = make_api(Boom())

    res = client.get("/keywords/search", params={"q": "   "})

    assert res.status_code == 200
    assert res.json() == []


def test_keyword_films_mapped_to_summaries(make_api):
    """GET /keywords/{id}/films maps discover results to KeywordFilm summaries."""
    fake = FakeTMDB(keyword_films={12377: [discover_result(500, (27,), 7.5)]})
    client = make_api(fake)

    res = client.get("/keywords/12377/films")

    assert res.status_code == 200
    body = res.json()
    assert len(body) == 1
    assert body[0]["tmdb_id"] == 500
    assert body[0]["title"] == "Film 500"
    assert body[0]["release_date"] == "2020-01-01"


def test_keyword_only_session_is_valid(make_api):
    """A session with no genres but a keyword is accepted and builds a deck."""
    fake = FakeTMDB(pages={("en", 1): [discover_result(700, (27,), 8.0)]})
    client = make_api(fake)

    res = client.post(
        "/sessions",
        json={"user_ids": [1, 2], "languages": ["en"], "genre_ids": [], "keyword_ids": [12377]},
    )

    assert res.status_code == 201
    assert [f["tmdb_id"] for f in res.json()["deck"]] == [700]


def test_session_with_no_genres_or_keywords_is_422(make_api):
    """Neither filter -> 422 (the broadened SPEC 9 rule)."""
    client = make_api(FakeTMDB())

    res = client.post(
        "/sessions",
        json={"user_ids": [1, 2], "languages": ["en"], "genre_ids": [], "keyword_ids": []},
    )

    assert res.status_code == 422
