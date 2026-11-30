# CLAUDE.md

Standing context for this repository. Read SPEC.md for the work itself.

## What this is

A couples movie picking app. Two people start a shared session, pick languages
and genres, then swipe independently through the same deck of films. A film both
people swipe right on becomes a match, and that is what they watch.

## Stack

- Backend: Python 3.12, FastAPI, SQLAlchemy 2.x, Alembic, pytest, httpx
- Database: PostgreSQL 16, run locally via Docker Compose
- Frontend: Next.js (App Router, TypeScript), Tailwind CSS, `motion` for swipe gestures
- External APIs: TMDB only. Groq is added later at M7 and must not appear before then.

## Layout

    backend/
      app/
        main.py          FastAPI app, router registration
        config.py        pydantic-settings
        db.py            engine and session factory
        models.py        SQLAlchemy models
        schemas.py       Pydantic request and response models
        tmdb.py          TMDB client, the ONLY module that calls TMDB
        scoring.py       pure functions, no I/O
        routers/         one module per resource
      tests/
      alembic/
      .env.example
    frontend/
      app/
      components/
      lib/
    docker-compose.yml
    SPEC.md
    CLAUDE.md

## Commands

    docker compose up -d                                  start Postgres
    cd backend && alembic upgrade head                     run migrations
    cd backend && uvicorn app.main:app --reload            backend on :8000
    cd backend && pytest                                   run tests
    cd frontend && npm run dev                             frontend on :3000

## Hard rules

1. `scoring.py` holds pure functions only. No database access, no HTTP, no
   `datetime.now()`. Everything a function needs is passed as an argument.
   This is not negotiable: it is what makes the scoring testable in isolation.
2. All TMDB access goes through `tmdb.py`. Tests mock that module and never
   touch the network. No test may require an API key to pass.
3. Do NOT use Next.js API routes or server actions for application logic. The
   frontend calls FastAPI. Logic split across two languages is the failure mode
   this rule exists to prevent.
4. In development the frontend proxies `/api/*` to `http://localhost:8000` using
   `next.config.js` rewrites. Do not configure CORS for local development.
5. Secrets live in `backend/.env`, which is gitignored. `backend/.env.example`
   is committed and lists every variable with a placeholder value. Never commit
   a real key, and never print a key in logs or error messages.
6. Full type hints on all Python. TypeScript strict mode on the frontend.
7. Schema changes go through Alembic migrations. Do not call
   `Base.metadata.create_all` anywhere outside test fixtures.
8. One milestone per commit. Do not begin a milestone until the previous one's
   tests pass.

## Working agreement

- Plan before writing code, then stop and wait for approval of the plan.
- When SPEC.md is silent or ambiguous, stop and ask. Do not guess, and do not
  invent behaviour the spec does not state. A wrong guess that passes its own
  tests is the worst outcome available.
- Do not add dependencies beyond those listed above without asking first.
- Do not build anything listed under "Out of scope" in SPEC.md, however small
  or obvious the addition seems.
