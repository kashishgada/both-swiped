"""API tests for POST /sessions/{id}/swipes (SPEC 7, 8, 9).

Each test first creates a real session (so a deck exists to swipe on) through the
API with a fake TMDB client, then exercises the swipe endpoint.
"""

from __future__ import annotations

from tests.conftest import FakeTMDB, discover_result

# Three films, all tagged with the one selected genre so all land in the deck.
_PAGES = {("en", 1): [
    discover_result(101, (53,), 7.0),
    discover_result(102, (53,), 6.5),
    discover_result(103, (53,), 6.0),
]}


def _new_session(client) -> int:
    body = {"user_ids": [1, 2], "languages": ["en"], "genre_ids": [53]}
    response = client.post("/sessions", json=body)
    assert response.status_code == 201
    return response.json()["session_id"]


def test_swipe_records_and_reports_no_match_yet(make_api):
    client = make_api(FakeTMDB(pages=_PAGES))
    sid = _new_session(client)

    response = client.post(f"/sessions/{sid}/swipes", json={"user_id": 1, "tmdb_id": 101, "decision": "like"})
    assert response.status_code == 201
    assert response.json() == {"matched": False}  # only one partner so far


def test_both_like_becomes_a_match(make_api):
    client = make_api(FakeTMDB(pages=_PAGES))
    sid = _new_session(client)

    client.post(f"/sessions/{sid}/swipes", json={"user_id": 1, "tmdb_id": 101, "decision": "like"})
    second = client.post(f"/sessions/{sid}/swipes", json={"user_id": 2, "tmdb_id": 101, "decision": "like"})
    assert second.json() == {"matched": True}


def test_reswipe_to_pass_unmatches(make_api):
    """Re-swiping inserts a new row and the latest decision wins: a match can be
    undone by a later pass (SPEC 4/8)."""
    client = make_api(FakeTMDB(pages=_PAGES))
    sid = _new_session(client)

    client.post(f"/sessions/{sid}/swipes", json={"user_id": 1, "tmdb_id": 101, "decision": "like"})
    client.post(f"/sessions/{sid}/swipes", json={"user_id": 2, "tmdb_id": 101, "decision": "like"})
    flipped = client.post(f"/sessions/{sid}/swipes", json={"user_id": 1, "tmdb_id": 101, "decision": "pass"})
    assert flipped.json() == {"matched": False}


def test_user_not_in_session_is_403(make_api):
    client = make_api(FakeTMDB(pages=_PAGES))
    sid = _new_session(client)

    response = client.post(f"/sessions/{sid}/swipes", json={"user_id": 999, "tmdb_id": 101, "decision": "like"})
    assert response.status_code == 403


def test_film_not_in_deck_is_422(make_api):
    client = make_api(FakeTMDB(pages=_PAGES))
    sid = _new_session(client)

    response = client.post(f"/sessions/{sid}/swipes", json={"user_id": 1, "tmdb_id": 424242, "decision": "like"})
    assert response.status_code == 422


def test_bad_decision_is_422(make_api):
    client = make_api(FakeTMDB(pages=_PAGES))
    sid = _new_session(client)

    response = client.post(f"/sessions/{sid}/swipes", json={"user_id": 1, "tmdb_id": 101, "decision": "maybe"})
    assert response.status_code == 422


def test_swipe_on_unknown_session_is_404(make_api):
    client = make_api(FakeTMDB(pages=_PAGES))
    response = client.post("/sessions/9999/swipes", json={"user_id": 1, "tmdb_id": 101, "decision": "like"})
    assert response.status_code == 404
