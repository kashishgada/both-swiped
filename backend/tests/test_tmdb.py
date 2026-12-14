"""Tests for the TMDB client.

Every TMDB response is mocked by monkeypatching httpx.get, so these tests never
touch the network and never need a real API key (CLAUDE.md hard rule 2). They
cover the two query shapes and all of the SPEC 9 error behaviour.
"""

from __future__ import annotations

import httpx
import pytest

from app.tmdb import TMDBClient, TMDBNotFound, TMDBUnavailable


def _response(status: int, body: dict | None = None) -> httpx.Response:
    """Build an httpx.Response the client can read, with a dummy request attached
    (required for Response.raise_for_status to work)."""
    return httpx.Response(
        status, json=body or {}, request=httpx.Request("GET", "https://tmdb.test")
    )


class _FakeGet:
    """Stand-in for httpx.get. Returns queued responses in order and records the
    params it was called with; a queued Exception is raised instead of returned."""

    def __init__(self, *responses: object) -> None:
        self._queue = list(responses)
        self.calls: list[dict] = []

    def __call__(self, url, headers=None, params=None, timeout=None):
        self.calls.append({"url": url, "params": params})
        item = self._queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch):
    """Make rate-limit pacing and the 429 retry delay instant so tests are fast."""
    monkeypatch.setattr("app.tmdb.time.sleep", lambda *_: None)


# --- discover query shape ---------------------------------------------------

def test_discover_joins_genres_with_or_not_and(monkeypatch):
    # The single most important query-shape rule (SPEC 6): genres use | (OR).
    # A comma would mean AND and return almost nothing.
    fake = _FakeGet(_response(200, {"results": [], "total_results": 0}))
    monkeypatch.setattr("app.tmdb.httpx.get", fake)

    TMDBClient().discover(language="hi", genre_ids=[53, 35, 10749], vote_count_gte=25)

    sent = fake.calls[0]["params"]
    assert sent["with_genres"] == "53|35|10749"
    assert "," not in sent["with_genres"]
    # One language per call, applied as with_original_language (SPEC 2).
    assert sent["with_original_language"] == "hi"


# --- detail fetch -----------------------------------------------------------

def test_detail_returns_runtime_keywords_and_trailer(monkeypatch):
    body = {
        "id": 671,
        "runtime": 152,
        "keywords": {"keywords": [{"id": 1, "name": "magic"}, {"id": 2, "name": "witch"}]},
        "videos": {"results": [
            {"key": "teaser1", "site": "YouTube", "type": "Teaser", "official": True},
            {"key": "trailer1", "site": "YouTube", "type": "Trailer", "official": True},
        ]},
    }
    fake = _FakeGet(_response(200, body))
    monkeypatch.setattr("app.tmdb.httpx.get", fake)

    result = TMDBClient().detail(671)

    # id + name per keyword; the Trailer wins over the Teaser for trailer_key.
    assert result == {
        "tmdb_id": 671,
        "runtime": 152,
        "keywords": [{"id": 1, "name": "magic"}, {"id": 2, "name": "witch"}],
        "trailer_key": "trailer1",
    }
    # keywords AND videos come back in the one request (SPEC 5: no extra calls).
    assert fake.calls[0]["params"]["append_to_response"] == "keywords,videos"


def test_genres_returns_id_name_list(monkeypatch):
    body = {"genres": [{"id": 28, "name": "Action"}, {"id": 35, "name": "Comedy"}]}
    fake = _FakeGet(_response(200, body))
    monkeypatch.setattr("app.tmdb.httpx.get", fake)

    result = TMDBClient().genres()

    assert result == [{"id": 28, "name": "Action"}, {"id": 35, "name": "Comedy"}]
    assert fake.calls[0]["url"].endswith("/genre/movie/list")


# --- SPEC 9 error handling --------------------------------------------------

def test_missing_film_raises_not_found(monkeypatch):
    monkeypatch.setattr("app.tmdb.httpx.get", _FakeGet(_response(404)))
    with pytest.raises(TMDBNotFound):
        TMDBClient().detail(999999999)


def test_server_error_raises_unavailable(monkeypatch):
    monkeypatch.setattr("app.tmdb.httpx.get", _FakeGet(_response(503)))
    with pytest.raises(TMDBUnavailable):
        TMDBClient().discover(language="en", genre_ids=[18], vote_count_gte=100)


def test_timeout_raises_unavailable(monkeypatch):
    monkeypatch.setattr("app.tmdb.httpx.get", _FakeGet(httpx.TimeoutException("slow")))
    with pytest.raises(TMDBUnavailable):
        TMDBClient().discover(language="en", genre_ids=[18], vote_count_gte=100)


def test_rate_limit_retries_once_then_succeeds(monkeypatch):
    # First call rate-limited, retry succeeds (SPEC 9: retry once after 2s).
    fake = _FakeGet(_response(429), _response(200, {"results": [], "total_results": 0}))
    monkeypatch.setattr("app.tmdb.httpx.get", fake)

    TMDBClient().discover(language="en", genre_ids=[18], vote_count_gte=100)

    assert len(fake.calls) == 2  # proves exactly one retry happened


def test_rate_limit_still_429_after_retry_raises(monkeypatch):
    fake = _FakeGet(_response(429), _response(429))
    monkeypatch.setattr("app.tmdb.httpx.get", fake)

    with pytest.raises(TMDBUnavailable):
        TMDBClient().discover(language="en", genre_ids=[18], vote_count_gte=100)
    assert len(fake.calls) == 2  # original + one retry, then give up
