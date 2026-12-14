# Deploying both-swiped

The app has three pieces, each hosted separately and wired together with
environment variables:

| Piece    | Host   | Free tier note                              |
| -------- | ------ | ------------------------------------------- |
| Database | Neon   | Serverless Postgres, persists on free tier  |
| Backend  | Render | Sleeps after ~15 min idle (~10-15s cold start) |
| Frontend | Vercel | Built for Next.js                           |

There is no CORS: the frontend proxies `/api/*` to the backend via a Next.js
rewrite whose target is the `BACKEND_URL` env var.

Local test data does **not** migrate — the cloud database starts empty and is
built from the Alembic migrations.

---

## 1. Database — Neon

1. Create a project at https://neon.tech (free). Pick a region near you.
2. Copy its connection string. It looks like:
   `postgresql://user:pass@ep-xxx.region.aws.neon.tech/dbname?sslmode=require`
3. **Rewrite the driver prefix** for SQLAlchemy + psycopg 3:
   `postgresql+psycopg://user:pass@ep-xxx.../dbname?sslmode=require`
   This exact string is the `DATABASE_URL` used by Render below. (Alembic runs
   on the backend at deploy time and builds the schema — no manual step here.)

## 2. Backend — Render

1. Render dashboard -> **New -> Blueprint** -> select this repo. It reads
   `render.yaml` (service `both-swiped-api`, root `backend`).
2. Set the two secret env vars (marked `sync:false`, so not in the repo):
   - `DATABASE_URL` = the Neon string from step 1 (the `postgresql+psycopg://` one)
   - `TMDB_API_TOKEN` = your TMDB v4 bearer token
3. Deploy. The start command runs `alembic upgrade head` (creating the tables in
   Neon on first boot) then starts uvicorn.
4. Note the service URL, e.g. `https://both-swiped-api.onrender.com`. Check
   `https://both-swiped-api.onrender.com/docs` loads.

## 3. Frontend — Vercel

1. Vercel -> **Add New -> Project** -> import this repo. Set **Root Directory**
   to `frontend`.
2. Add an Environment Variable:
   - `BACKEND_URL` = the Render URL from step 2 (no trailing slash)
3. Deploy. Confirm the app loads on the `*.vercel.app` URL and can create a
   session (that proves the proxy -> Render -> Neon path works end to end).

## 4. Custom domain — `swiped.kashishgada.me` (Namecheap)

1. In Vercel, project -> **Settings -> Domains** -> add `swiped.kashishgada.me`.
   Vercel shows the DNS record to create (a CNAME to `cname.vercel-dns.com`).
2. In Namecheap -> domain `kashishgada.me` -> **Advanced DNS**, add:
   - Type `CNAME`, Host `swiped`, Value `cname.vercel-dns.com`, TTL Automatic
3. Wait for DNS to propagate (minutes to an hour); Vercel issues HTTPS
   automatically. The app is then live at https://swiped.kashishgada.me.

(The backend can keep its `*.onrender.com` URL — only the frontend needs the
pretty domain. `BACKEND_URL` stays pointed at Render.)
