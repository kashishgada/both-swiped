"""API tests for GET /sessions/{id}/matches and the watched endpoint (SPEC 7, 8).

Matches are built up through real swipe calls, then read back, so these exercise
the whole stack: swipe recording -> live match derivation -> response shaping.
"""

from __future__ import annotations

from tests.conftest import FakeTMDB, discover_result

_PAGES = {("en", 1): [
    discover_result(101, (53,), 7.0),
    discover_result(102, (53,), 6.5),
    discover_result(103, (53,), 6.0),
]}


def _new_session(client) -> int:
    body = {"user_ids": [1, 2], "languages": ["en"], "genre_ids": [53]}
    return client.post("/sessions", json=body).json()["session_id"]


def _both_like(client, sid, tmdb_id):
    client.post(f"/sessions/{sid}/swipes", json={"user_id": 1, "tmdb_id": tmdb_id, "decision": "like"})
    client.post(f"/sessions/{sid}/swipes", json={"user_id": 2, "tmdb_id": tmdb_id, "decision": "like"})


def test_matches_newest_first(make_api):
    """Two films matched in sequence come back newest match first (SPEC 8)."""
    client = make_api(FakeTMDB(pages=_PAGES))
    sid = _new_session(client)

    _both_like(client, sid, 101)  # completes first
    _both_like(client, sid, 103)  # completes second -> should be first in list

    matches = client.get(f"/sessions/{sid}/matches").json()["matches"]
    assert [m["tmdb_id"] for m in matches] == [103, 101]
    assert all(m["watched"] is False for m in matches)
    assert matches[0]["title"] == "Film 103"  # film data inline


def test_no_matches_is_empty_list(make_api):
    client = make_api(FakeTMDB(pages=_PAGES))
    sid = _new_session(client)
    client.post(f"/sessions/{sid}/swipes", json={"user_id": 1, "tmdb_id": 101, "decision": "like"})

    assert client.get(f"/sessions/{sid}/matches").json()["matches"] == []


def test_dropped_match_disappears(make_api):
    """A later pass removes a film from the match list (SPEC 8 removal case)."""
    client = make_api(FakeTMDB(pages=_PAGES))
    sid = _new_session(client)
    _both_like(client, sid, 101)
    client.post(f"/sessions/{sid}/swipes", json={"user_id": 1, "tmdb_id": 101, "decision": "pass"})

    assert client.get(f"/sessions/{sid}/matches").json()["matches"] == []


def test_mark_watched_then_flag_is_true(make_api):
    client = make_api(FakeTMDB(pages=_PAGES))
    sid = _new_session(client)
    _both_like(client, sid, 101)

    marked = client.post(f"/sessions/{sid}/matches/101/watched")
    assert marked.status_code == 200
    body = marked.json()
    assert body["session_id"] == sid and body["tmdb_id"] == 101 and body["watched_at"]

    matches = client.get(f"/sessions/{sid}/matches").json()["matches"]
    assert matches[0]["tmdb_id"] == 101 and matches[0]["watched"] is True


def test_mark_watched_is_idempotent(make_api):
    """Marking watched twice does not error (upsert) and stays watched."""
    client = make_api(FakeTMDB(pages=_PAGES))
    sid = _new_session(client)
    _both_like(client, sid, 101)

    assert client.post(f"/sessions/{sid}/matches/101/watched").status_code == 200
    assert client.post(f"/sessions/{sid}/matches/101/watched").status_code == 200


def test_watched_survives_match_dropping_out(make_api):
    """SPEC 8: a match_watched row is left untouched when the match drops out.
    Mark watched, then break the match -- the watched row still exists (so if the
    film re-matches later it is still flagged watched)."""
    client = make_api(FakeTMDB(pages=_PAGES))
    sid = _new_session(client)
    _both_like(client, sid, 101)
    client.post(f"/sessions/{sid}/matches/101/watched")
    client.post(f"/sessions/{sid}/swipes", json={"user_id": 1, "tmdb_id": 101, "decision": "pass"})
    assert client.get(f"/sessions/{sid}/matches").json()["matches"] == []  # dropped

    # Re-form the match; it should still read as watched.
    client.post(f"/sessions/{sid}/swipes", json={"user_id": 1, "tmdb_id": 101, "decision": "like"})
    matches = client.get(f"/sessions/{sid}/matches").json()["matches"]
    assert matches[0]["tmdb_id"] == 101 and matches[0]["watched"] is True


def test_matches_unknown_session_404(make_api):
    client = make_api(FakeTMDB(pages=_PAGES))
    assert client.get("/sessions/9999/matches").status_code == 404


def test_watched_film_not_in_deck_422(make_api):
    client = make_api(FakeTMDB(pages=_PAGES))
    sid = _new_session(client)
    assert client.post(f"/sessions/{sid}/matches/424242/watched").status_code == 422
