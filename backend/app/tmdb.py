"""Client for the TMDB API.

This is the ONLY module that talks to TMDB (CLAUDE.md hard rule 2). Everything
else in the backend goes through here, and tests mock this module rather than
reaching the network.

This first version covers just the discover query that finds candidate films for
a deck. Lazy film-detail fetch, rate limiting, and the SPEC section 9 error
handling each arrive in their own later commit.
"""

from __future__ import annotations

from datetime import date

import httpx

from .config import settings

# Per-request timeout. TMDB allows 40 requests / 10 seconds; the pacing that
# respects that limit is added in a later commit, not here.
_TIMEOUT = httpx.Timeout(10.0)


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

    def _get(self, path: str, params: dict[str, object]) -> dict:
        """Make one GET request and return the parsed JSON body.

        Deliberately tiny: this is the single seam through which every TMDB call
        passes, so the retry and error mapping of SPEC section 9 can be added
        here once, later, and apply to all callers.
        """
        url = f"{self._base_url}{path}"
        response = httpx.get(url, headers=self._headers, params=params, timeout=_TIMEOUT)
        response.raise_for_status()  # interim; replaced by SPEC 9 handling later
        return response.json()

    def discover(
        self,
        *,
        language: str,
        genre_ids: list[int],
        vote_count_gte: int,
        page: int = 1,
        release_date_lte: str | None = None,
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
        params = {
            "with_original_language": language,
            "with_genres": "|".join(str(g) for g in genre_ids),
            "primary_release_date.lte": release_date_lte or date.today().isoformat(),
            "with_release_type": "3|4",  # theatrical + digital
            "vote_count.gte": vote_count_gte,
            "sort_by": "popularity.desc",
            "include_adult": "false",
            "include_video": "false",
            "page": page,
        }
        return self._get("/discover/movie", params)

    def detail(self, tmdb_id: int) -> dict:
        """Fetch one film's detail: runtime and keywords in a SINGLE request.

        SPEC section 5: use append_to_response=keywords so runtime and keywords
        come back together. Do NOT call /movie/{id} and /movie/{id}/keywords
        separately. This is called lazily -- one film at a time, when the
        frontend asks for it -- never for the whole 60-film deck at once.
        """
        data = self._get(f"/movie/{tmdb_id}", {"append_to_response": "keywords"})

        # TMDB nests the keyword list two levels deep in this reply:
        #   data["keywords"]["keywords"] -> [{"id": 9663, "name": "sequel"}, ...]
        # We want a flat list of just the names, e.g. ["sequel", "heist"].
        #
        keyword_names: list[str] = [k["name"] for k in data["keywords"]["keywords"]]

        # Return a small, clean dict -- only the fields the rest of the app needs,
        # not TMDB's giant raw response. runtime can be null for some films.
        return {
            "tmdb_id": data["id"],
            "runtime": data.get("runtime"),
            "keywords": keyword_names,
        }
