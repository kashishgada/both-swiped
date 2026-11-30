# SPEC: milestones M0 to M4

Covers project setup, the TMDB client, the schema, deck generation with genre
scoring, and sessions with swipes and matches. Personalization (M6) and the
chatbot (M7) are specified separately and must not be built yet.

## 1. Out of scope for M0 to M4

Do not build any of these, even partially:

- Personalized or weight based scoring of any kind
- Authentication, passwords, sessions tokens, or user login
- The chatbot, Groq, or any LLM call
- Any deployment config beyond `docker-compose.yml` for local Postgres
- Websockets or server sent events
- Any trained model, embedding, or vector search
- Recommendation calls to TMDB (`/recommendations`, `/similar`)

## 2. Supported languages

A fixed list, exposed by the API, rendered as a multi select. ISO 639-1 codes.

    en English, hi Hindi, ko Korean, de German, gu Gujarati, mr Marathi,
    ta Tamil, te Telugu, ml Malayalam, kn Kannada, bn Bengali, pa Punjabi,
    ja Japanese, es Spanish, fr French

Applied to TMDB as `with_original_language`. Never `with_original_language`
combined with `with_origin_country`.

TMDB accepts one value for `with_original_language`. For a multi language
selection, issue one discover query per language and pool the results before
scoring. This is stated explicitly because the obvious comma separated guess
is wrong and fails silently by returning nothing.

## 3. Vote count floors

Per language minimum `vote_count`, because regional cinema never reaches the
thresholds that make sense for English. These values are PROVISIONAL and must
be replaced by the output of the M1 calibration script before M3 is considered
done.

    en 100, ja 50, ko 50, es 50, fr 50, hi 25, de 25, ta 10, te 10,
    ml 10, kn 5, bn 5, mr 5, pa 0, gu 0

Stored in `config.py` as a dict, not scattered through call sites.

## 4. Data model

    users            id PK, name TEXT UNIQUE NOT NULL, created_at
    sessions         id PK, created_at, filters_json JSONB NOT NULL
    session_users    session_id FK, user_id FK, PK(session_id, user_id)
    session_deck     session_id FK, position INT, tmdb_id INT,
                     PK(session_id, position), UNIQUE(session_id, tmdb_id)
    movies           tmdb_id PK, title, original_language, release_date DATE NULL,
                     overview TEXT, poster_path TEXT NULL, vote_average REAL,
                     vote_count INT, runtime INT NULL, detail_fetched_at TIMESTAMP NULL,
                     fetched_at TIMESTAMP NOT NULL
    genres           genre_id PK, name
    keywords         keyword_id PK, name
    movie_genres     tmdb_id FK, genre_id FK, PK(tmdb_id, genre_id)
    movie_keywords   tmdb_id FK, keyword_id FK, PK(tmdb_id, keyword_id)
    swipes           id PK, session_id FK, user_id FK, tmdb_id FK,
                     decision TEXT CHECK (decision IN ('like','pass')),
                     swiped_at TIMESTAMP NOT NULL
    match_watched    session_id FK, tmdb_id FK, watched_at TIMESTAMP,
                     PK(session_id, tmdb_id)

Three decisions that must be implemented exactly as written:

**`session_deck` is persisted, never regenerated.** The deck is built once when
the session is created and both users are served that same stored order. If the
deck is rebuilt per request the two users see different films and can never
match. This is the easiest serious bug to introduce in this project.

**`swipes` is append only.** No unique constraint on (session_id, user_id,
tmdb_id), no UPDATE, no DELETE. Re swiping the same film inserts another row.
Current state is always the row with the greatest `swiped_at` for that
(session_id, user_id, tmdb_id), ties broken by greatest `id`.

**There is no `matches` table.** Matches are derived by query, specified in
section 8. `match_watched` records only the explicit act of marking a match
watched.

## 5. TMDB usage

Base URL `https://api.themoviedb.org/3`. Auth by bearer token read from
`TMDB_API_TOKEN`. Rate limit is 40 requests per 10 seconds, so the client
must serialise requests with a small delay rather than firing concurrently.

Attribution: the frontend footer must display "This product uses the TMDB API
but is not endorsed or certified by TMDB." This is a requirement, not a nicety.

### Deck candidate query, one per selected language

    GET /discover/movie
      with_original_language   = <language code>
      with_genres              = <selected genre ids joined with |>
      primary_release_date.lte = <today, YYYY-MM-DD>
      with_release_type        = 3|4
      vote_count.gte           = <floor for this language>
      sort_by                  = popularity.desc
      include_adult            = false
      include_video            = false
      page                     = 1, 2, 3

Genres are joined with `|` (OR), never `,` (AND). A comma means every genre
must be present and returns almost nothing for three selections.

### Film detail, fetched lazily

    GET /movie/{tmdb_id}?append_to_response=keywords

One call returns runtime and keywords together. Do NOT call `/movie/{id}` and
`/movie/{id}/keywords` separately.

Detail is fetched lazily, never for the whole candidate pool. A 60 film deck
must not trigger 60 detail calls at session creation. Fetch detail for a film
when the frontend requests it, and have the frontend prefetch three ahead.
Cache in `movies.runtime`, `movie_keywords`, and set `detail_fetched_at`.

## 6. Deck generation and genre scoring

1. For each selected language, fetch pages 1 to 3 of the discover query
2. Pool all results and deduplicate by `tmdb_id`
3. Upsert each result into `movies` and `movie_genres` from the response's
   `genre_ids`
4. Score each candidate: `matched` is the count of the user selected genres
   present in that film's `genre_ids`
5. Sort by `matched` DESC, then `vote_average` DESC, then `tmdb_id` ASC
6. Truncate to 60 and write to `session_deck` with `position` 0 to 59

The `tmdb_id` ASC final tiebreak is required. Without a fully deterministic
sort the tests are flaky and will waste hours.

Pages 1 to 3 rather than page 1 exists because TMDB sorts by popularity, not by
genre match. Scoring a single page of 20 never surfaces the films that match
every selected genre.

### Worked example

Selected genres: 53 Thriller, 35 Comedy, 10749 Romance.

    film  genre_ids           matched  vote_average  expected position
    B     [35, 10749, 18]     2        7.4           0
    A     [53, 35]            2        6.8           1
    C     [53, 28]            1        7.9           2
    D     [10749]             1        6.2           3
    E     [18, 36]            0        8.1           4

E matches nothing and should never be returned by an OR query. If it appears
anyway it sorts last. Include this as a test case.

## 7. API

    GET  /health                                  -> {"status": "ok"}
    GET  /languages                               -> the section 2 list
    GET  /genres                                  -> TMDB movie genres, cached in `genres`
    POST /users                {name}              -> creates or returns existing by name
    POST /sessions             {user_ids, languages, genre_ids}
                                                  -> creates session, builds and stores deck
    GET  /sessions/{id}/deck                      -> deck in position order, film data inline
    GET  /sessions/{id}/films/{tmdb_id}           -> film with runtime and keywords, lazy fetch
    POST /sessions/{id}/swipes {user_id, tmdb_id, decision}
                                                  -> records swipe, returns {matched: bool}
    GET  /sessions/{id}/matches                   -> derived matches, newest match first
    POST /sessions/{id}/matches/{tmdb_id}/watched -> upserts match_watched

`POST /sessions` requires exactly two `user_ids` in M0 to M4. More than two is
out of scope and must be rejected.

## 8. Match detection

A film is a match for a session when **every** user in `session_users` has a
current decision of `like` for it. Current decision is defined in section 4.

`GET /sessions/{id}/matches` returns matches ordered by the time the match
completed, which is the latest `swiped_at` among the deciding like rows,
newest first.

### Worked example

Session S, users 1 and 2. Swipes inserted in this order:

    1  u1 101 like
    2  u1 102 pass
    3  u2 101 pass
    4  u2 102 like
    5  u1 103 like
    6  u2 103 like     -> 103 becomes a match
    7  u1 101 like     -> duplicate of the current decision, no change
    8  u2 101 like     -> 101 becomes a match, superseding swipe 3

Matches are `[101, 103]`, newest first, because 101 completed at swipe 8 and
103 at swipe 6.

If swipe 9 is `u1 103 pass`, then 103 is no longer a match and drops out of
the list. Any `match_watched` row for 103 is left untouched.

Both of these are required test cases.

## 9. Error cases

    situation                                  behaviour
    POST /sessions with != 2 user_ids          422, message naming the limit
    POST /sessions with empty languages        422
    POST /sessions with empty genre_ids        422
    POST /sessions where discover yields 0     201 with an empty deck, plus a
                                               `warning` field in the response
    swipe for a user not in the session        403
    swipe for a tmdb_id not in the deck        422
    swipe with decision not like or pass       422
    GET deck for unknown session id            404
    detail fetch for a film TMDB does not have 404, and do not cache a negative
    TMDB returns 429                           retry once after 2 seconds, then
                                               502 with a clear message
    TMDB returns 5xx or times out              502, never a 500 from our code
    TMDB_API_TOKEN missing at startup          fail fast at startup with a clear
                                               message, do not start the server

## 10. Milestones and definition of done

**M0 Skeleton.** Repo layout per CLAUDE.md, `docker-compose.yml` with Postgres
16, FastAPI app with `/health`, `config.py` reading `.env`, `.env.example`
committed, `.gitignore` covering `.env`, pytest running with one passing test,
Next.js app created with the `/api` rewrite configured and a page that displays
the result of `/health`.
Done when: `docker compose up -d`, `uvicorn`, `pytest` and `npm run dev` all
work from a clean clone, and the frontend page shows the backend health status.

**M1 TMDB client and calibration.** `tmdb.py` with discover and detail methods,
rate limit handling, and the error behaviour from section 9. Plus a standalone
script `scripts/calibrate_votes.py` that, for every language in section 2 and
every floor in [0, 5, 10, 25, 50, 100], calls discover and prints a table of
`total_results`.
Done when: the script runs and prints the table, `tmdb.py` has tests with all
TMDB responses mocked, and no test needs a key. The human then reads the table
and replaces the section 3 floors.

**M2 Schema.** SQLAlchemy models and the Alembic migration for every table in
section 4, with the constraints exactly as written.
Done when: `alembic upgrade head` creates the schema on an empty database,
`alembic downgrade base` reverses it cleanly, and a test asserts that `swipes`
accepts two rows with the same (session_id, user_id, tmdb_id).

**M3 Deck pipeline.** `scoring.py` with the pure genre scoring function, the
deck builder, and `POST /sessions` plus `GET /sessions/{id}/deck`.
Done when: one test per row of the section 6 worked example, a test proving the
same session returns a byte identical deck order on repeated calls, a test that
a three genre selection uses `|` and not `,` in the outgoing query, and all
TMDB calls mocked.

**M4 Swipes and matches.** Swipe recording, current decision resolution, match
derivation, lazy detail fetch, and the watched endpoint.
Done when: tests cover all nine swipes of the section 8 worked example including
the removal case, a test proves re swiping inserts rather than updates, a test
proves a 60 film deck triggers zero detail calls at session creation, and the
section 9 error cases each have a test.
