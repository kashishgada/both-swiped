"""Client for the TMDB API.

This is the ONLY module that talks to TMDB (CLAUDE.md hard rule 2). Everything
else in the backend goes through here, and tests mock this module rather than
reaching the network.

It exposes the discover query (candidate films for a deck) and the lazy film
detail fetch (runtime + keywords). Every request passes through one seam, _get,
which paces requests under TMDB's rate limit and maps failures to the two
exceptions below so the rest of the app never sees a raw network error.
"""

from __future__ import annotations

import time
from datetime import date

import httpx

from .config import settings

# Per-request timeout for a single TMDB call.
_TIMEOUT = httpx.Timeout(10.0)

# TMDB allows 40 requests / 10 seconds. 10 / 40 = 0.25s, so leaving at least a
# quarter-second between requests keeps us safely under the limit without any
# concurrency (SPEC 5 says serialise requests rather than fire them in parallel).
_MIN_SECONDS_BETWEEN_REQUESTS = 0.25

# SPEC 9: on a 429 (rate limited) we wait this long and retry exactly once.
_RATE_LIMIT_RETRY_DELAY = 2.0


class TMDBUnavailable(Exception):
    """TMDB failed in a way that is not our fault: a server error (5xx), a
    timeout, a network error, or a 429 that persisted after one retry.

    Routers translate this into an HTTP 502 so our own code never returns a 500
    for a TMDB outage (SPEC 9: "502, never a 500 from our code")."""


class TMDBNotFound(Exception):
    """TMDB has no resource at the requested path (404). This is NOT a failure on
    our side -- e.g. a detail fetch for a film TMDB does not have. The router
    turns it into a 404 and must not cache the negative result (SPEC 9)."""


class TMDBClient:
    """Thin wrapper over the TMDB REST API.

    One instance holds the auth header and reuses a single connection pool. Tests
    construct it with an explicit base_url/token; normal code uses the defaults,
    which come from config.
    """

    def __init__(
        self,
        base_url: str = settings.tmdb_base_url,
        token: str = settings.tmdb_api_token,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._headers = {
            "Authorization": f"Bearer {token}",
            "accept": "application/json",
        }
        # monotonic timestamp of the last request, used to pace the next one.
        # Starts at 0.0 so the very first request never waits.
        self._last_request_at = 0.0

    def _pace(self) -> None:
        """Sleep just long enough that successive requests stay under the rate
        limit. Called immediately before every request."""
        elapsed = time.monotonic() - self._last_request_at
        if elapsed < _MIN_SECONDS_BETWEEN_REQUESTS:
            time.sleep(_MIN_SECONDS_BETWEEN_REQUESTS - elapsed)
        self._last_request_at = time.monotonic()

    def _get(self, path: str, params: dict[str, object]) -> dict:
        """Make one GET request and return the parsed JSON body.

        This is the single seam every TMDB call passes through, so all of the
        SPEC 9 behaviour lives here once: rate-limit pacing, one retry on a 429,
        and mapping every failure mode to TMDBUnavailable / TMDBNotFound.
        """
        url = f"{self._base_url}{path}"

        # At most two attempts: the original, plus one retry after a 429.
        for attempt in (1, 2):
            self._pace()
            try:
                response = httpx.get(
                    url, headers=self._headers, params=params, timeout=_TIMEOUT
                )
            except httpx.TimeoutException as exc:
                raise TMDBUnavailable(f"TMDB timed out for {path}") from exc
            except httpx.RequestError as exc:
                # DNS failure, connection refused, etc. -- a transport problem.
                raise TMDBUnavailable(f"Could not reach TMDB for {path}") from exc

            if response.status_code == 429 and attempt == 1:
                # Rate limited: wait and retry exactly once (SPEC 9).
                time.sleep(_RATE_LIMIT_RETRY_DELAY)
                continue
            if response.status_code == 429:
                raise TMDBUnavailable("TMDB is rate limiting us (429 after retry)")
            if response.status_code == 404:
                raise TMDBNotFound(f"TMDB has no resource at {path}")
            if response.status_code >= 500:
                raise TMDBUnavailable(
                    f"TMDB server error {response.status_code} for {path}"
                )

            # Any other non-2xx here would be our bug (bad params, bad token), so
            # let it raise loudly rather than hide it.
            response.raise_for_status()
            return response.json()

        # Unreachable: the loop either returns or raises on every path. Kept as a
        # safety net so a future edit to the loop can't silently fall through.
        raise TMDBUnavailable(f"TMDB request to {path} failed after retry")

    def discover(
        self,
        *,
        language: str,
        genre_ids: list[int],
        vote_count_gte: int,
        page: int = 1,
        release_date_lte: str | None = None,
        keyword_ids: list[int] | None = None,
    ) -> dict:
        """Run one /discover/movie query for a SINGLE language.

        TMDB accepts only one value for with_original_language, so a multi-language
        selection means calling this once per language and pooling the results
        (SPEC section 2). That pooling is the caller's job, not this method's.

        genre_ids are joined with "|" (OR): a film matches if it has ANY selected
        genre. Joining with "," would mean AND and return almost nothing (SPEC 6).

        vote_count_gte is the per-language floor. The caller passes it in so this
        client stays unaware of the floor table.
        """
        params: dict[str, object] = {
            "with_original_language": language,
            "primary_release_date.lte": release_date_lte or date.today().isoformat(),
            "with_release_type": "3|4",  # theatrical + digital
            "vote_count.gte": vote_count_gte,
            "sort_by": "popularity.desc",
            "include_adult": "false",
            "include_video": "false",
            "page": page,
        }
        # Both filters join with "|" (OR) and are omitted when empty: a session
        # can be built from genres, keywords, or both, so neither is always sent.
        if genre_ids:
            params["with_genres"] = "|".join(str(g) for g in genre_ids)
        if keyword_ids:
            params["with_keywords"] = "|".join(str(k) for k in keyword_ids)
        return self._get("/discover/movie", params)

    def genres(self) -> list[dict]:
        """Fetch TMDB's official movie-genre list: [{"id", "name"}, ...] (SPEC 7).

        One call returns the whole vocabulary. The caller caches it in the genres
        table; every genre_id that discover can return is in this list, which is
        why caching it fixes the placeholder names the deck builder inserts.
        """
        data = self._get("/genre/movie/list", {})
        return [{"id": g["id"], "name": g["name"]} for g in data["genres"]]

    def search_keywords(self, query: str) -> list[dict]:
        """Search TMDB's keyword vocabulary: [{"id", "name"}, ...].

        Powers the setup keyword picker -- the user types "zombie" and we offer
        the matching keyword ids that discover(keyword_ids=...) understands.
        """
        data = self._get("/search/keyword", {"query": query})
        return [{"id": k["id"], "name": k["name"]} for k in data.get("results", [])]

    def films_by_keyword(self, keyword_id: int, page: int = 1) -> list[dict]:
        """Popular films tagged with one keyword, for the non-destructive
        "browse related" view. No language/genre/vote-floor constraints: this is
        an exploration peek, not a session deck, so it stays deliberately broad.
        """
        data = self._get(
            "/discover/movie",
            {
                "with_keywords": str(keyword_id),
                "sort_by": "popularity.desc",
                "include_adult": "false",
                "include_video": "false",
                "page": page,
            },
        )
        return data.get("results", [])

    def detail(self, tmdb_id: int) -> dict:
        """Fetch one film's detail: runtime, keywords and a trailer in ONE request.

        SPEC section 5: use append_to_response=keywords,videos so runtime,
        keywords and the video list all come back together. Do NOT call
        /movie/{id} and /movie/{id}/keywords separately. This is called lazily --
        one film at a time, when the frontend asks for it -- never for the whole
        deck at once.
        """
        data = self._get(
            f"/movie/{tmdb_id}", {"append_to_response": "keywords,videos"}
        )

        # TMDB nests the keyword list two levels deep in this reply:
        #   data["keywords"]["keywords"] -> [{"id": 9663, "name": "sequel"}, ...]
        # We keep BOTH id and name per keyword: the id is needed to cache the
        # link in movie_keywords (which FKs to keywords.keyword_id), and the name
        # is what the frontend shows. Callers that only want names map over these.
        keywords = [
            {"id": k["id"], "name": k["name"]} for k in data["keywords"]["keywords"]
        ]

        # Videos live under data["videos"]["results"]; _pick_trailer_key distils
        # that list down to the single YouTube key the UI links to (or None).
        videos = data.get("videos", {}).get("results", [])

        # Return a small, clean dict -- only the fields the rest of the app needs,
        # not TMDB's giant raw response. runtime can be null for some films.
        return {
            "tmdb_id": data["id"],
            "runtime": data.get("runtime"),
            "keywords": keywords,
            "trailer_key": _pick_trailer_key(videos),
        }


def _pick_trailer_key(videos: list[dict]) -> str | None:
    """Choose the best trailer's YouTube key from TMDB's videos list, or None.

    Each entry looks like:
      {"key": "abc123", "site": "YouTube", "type": "Trailer",
       "official": true, "published_at": "2011-06-29T..."}
    We only ever return a YouTube key, because the frontend builds a
    youtube.com/watch?v=<key> link from it; a non-YouTube video is unusable here.

    Ranking (best first): a real Trailer beats a Teaser; an official video beats a
    fan upload; the newest published wins the final tie. Clips, featurettes and
    the like never qualify -- a couple wants a trailer, not a two-minute clip.
    """
    type_rank = {"Trailer": 2, "Teaser": 1}
    candidates = [
        v for v in videos
        if v.get("site") == "YouTube" and v.get("type") in type_rank
    ]
    if not candidates:
        return None
    best = max(
        candidates,
        key=lambda v: (
            type_rank[v["type"]],
            1 if v.get("official") else 0,
            v.get("published_at") or "",
        ),
    )
    return best["key"]
