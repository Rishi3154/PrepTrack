# PrepTrack

![CI](https://github.com/Rishi3154/preptrack/actions/workflows/ci.yml/badge.svg)

A backend service for technical interview prep. It answers three questions every candidate has:

1. **What should I re-solve today?** Each coding problem is scheduled with the **SM-2 spaced-repetition algorithm** (the one behind Anki), so problems come back right before you'd forget them.
2. **Where am I weakest?** Attempts roll up into per-pattern stats (solve rate, recall quality, time), ranked by a weakness score.
3. **Am I ready for the behavioral round?** A STAR story bank tagged with 14 common behavioral themes (teamwork, conflict, failure, ambiguity and more) shows which themes still have no story, and a practice mode asks you a real interview question from your least-prepared theme.

It also tracks applications through a hiring funnel (applied → online assessment → interview → offer) with stage-to-stage conversion rates.

**Live demo:** https://preptrack-pied.vercel.app

**Stack:** Python, Flask, SQLite / Turso (libSQL), pytest, Docker, GitHub Actions. A small single-page web UI is served at `/`.

![PrepTrack screenshot](docs/screenshot.png)

## Run it

```bash
# Local
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python wsgi.py                      # http://127.0.0.1:8000

# Docker
docker compose up --build           # http://localhost:8000, data kept in a named volume
```

Run the tests:

```bash
pytest --cov=preptrack
```

## Deploy (Vercel + Turso)

Vercel runs the Flask app (`wsgi.py`) as a serverless function. Vercel has no persistent disk, so the
data lives in a free [Turso](https://turso.tech) database, which is SQLite-compatible: the same
schema and queries, reached over the network. Without `TURSO_DATABASE_URL` the app uses a local
SQLite file, as before.

```bash
turso db create preptrack                              # first time only
turso db show preptrack --url                          # -> TURSO_DATABASE_URL
turso db tokens create preptrack                       # -> TURSO_AUTH_TOKEN
vercel env add TURSO_DATABASE_URL production
vercel env add TURSO_AUTH_TOKEN production
vercel env add PREPTRACK_TRUSTED_PROXIES production    # value: 1
vercel deploy --prod
```

To move existing data from a SQLite file: `python scripts/copy_to_turso.py preptrack.db` with the
two `TURSO_*` variables set. It keeps every id and refuses to write into a database that has users.

`fly.toml` and the `Dockerfile` still work for hosts with a disk (Fly.io, Docker), using the SQLite file.

## API

All endpoints are under `/api/v1` and use JSON. Endpoints marked 🔒 need `Authorization: Bearer <token>`.
Errors always look like `{"error": {"code": "validation_error", "message": "..."}}`.

| Method | Path | Description |
|---|---|---|
| POST | `/auth/register` | Create an account, returns a token |
| POST | `/auth/login` | Returns a token (rate-limited per IP) |
| POST | `/auth/logout` 🔒 | Revoke the current token |
| GET | `/auth/me` 🔒 | Current user |
| POST | `/problems` 🔒 | Track a problem (`title`, `pattern`, `difficulty`, optional `url`) |
| GET | `/problems` 🔒 | List, filter by `pattern` / `difficulty`, paginate with `limit` / `offset` |
| GET / PATCH / DELETE | `/problems/{id}` 🔒 | Read (with attempt history), update, delete |
| POST | `/problems/{id}/attempts` 🔒 | Log a re-solve (`quality` 0–5, `minutes`, `solved`) and reschedule it |
| GET | `/reviews/today` 🔒 | Problems due today, most overdue first |
| GET | `/analytics/patterns` 🔒 | Per-pattern stats, weakest first |
| GET | `/analytics/summary` 🔒 | Due today, mastered, attempts in the last 7 days, daily streak |
| GET | `/themes` | Behavioral themes, each with typical interview questions |
| POST / GET | `/stories` 🔒 | Create or list STAR stories tagged with themes (filter by `theme`) |
| GET / PATCH / DELETE | `/stories/{id}` 🔒 | Read, update, delete a story |
| GET | `/stories/coverage` 🔒 | Stories per theme and the themes with none |
| GET | `/stories/practice` 🔒 | A practice question from your least-covered theme (or `?theme=`), with your matching stories |
| POST / GET | `/applications` 🔒 | Create or list applications (filter by `stage`) |
| PATCH / DELETE | `/applications/{id}` 🔒 | Update stage or details, delete |
| GET | `/applications/pipeline` 🔒 | Funnel counts and conversion rates |
| GET | `/healthz` | Health check |

Example:

```bash
TOKEN=$(curl -s -X POST localhost:8000/api/v1/auth/register \
  -H 'Content-Type: application/json' -d '{"email":"me@example.com","password":"long-password"}' | jq -r .token)

curl -s -X POST localhost:8000/api/v1/problems -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{"title":"Coin Change","pattern":"dp","difficulty":"medium"}'

curl -s -X POST localhost:8000/api/v1/problems/1/attempts -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{"quality":3,"minutes":28,"solved":true}'
# -> next review in 1 day, then 6 days, then interval x ease factor
```

## Design notes

- **Scheduling is a pure function.** `sm2.next_state(state, quality)` has no database or web code, so it's unit-tested on its own. An attempt and the problem's new schedule are written in **one transaction**.
- **An unsolved attempt always counts as a failed recall.** Its quality is capped at 2, which resets the problem to come back tomorrow.
- **Behavioral themes, not one company's list.** The 14 themes cover what most companies ask, whatever they call it (Amazon's Leadership Principles, other companies' core values). One story can be tagged with several themes, since a good story usually answers more than one question.
- **Funnel stats use stage history.** Every stage change is stored in `application_events`, so an application rejected after an interview still counts as having reached the interview.
- **Security basics:** passwords hashed with Werkzeug (scrypt/PBKDF2); tokens are random 256-bit values and only their SHA-256 hash is stored, with a 30-day expiry; login is rate-limited with a sliding-window limiter and returns `Retry-After`; login gives the same error for an unknown email and a wrong password; every query is scoped to the signed-in user, so other users' data returns 404.
- **Consistent validation.** One small validator handles types, required fields, enums, ranges, lengths and unknown fields for every endpoint, and request bodies are capped at 64 KB.
- **Indexed for the hot paths:** `(user_id, due_on)` for the daily review query and `(user_id, pattern)` for filtering and analytics.
- **Testable time.** The current date is injected through app config, so tests move a fake clock forward to check that problems come due on the right days.

## Performance

`scripts/benchmark.py` seeds 2,000 problems and 20,000 attempts, then times 300 requests per endpoint
(Flask test client, no network, one laptop-class CPU core):

| Endpoint | p50 | p95 |
|---|---|---|
| `GET /reviews/today` | 0.9 ms | 1.0 ms |
| `GET /problems?pattern=graphs` | 0.9 ms | 1.0 ms |
| `GET /analytics/summary` | 5.7 ms | 6.0 ms |
| `GET /analytics/patterns` | 9.5 ms | 11.0 ms |

A composite index on `attempts (problem_id, attempted_on)` cut `/analytics/summary` p95 from 19.0 ms to 6.0 ms.

## Project layout

```
preptrack/
  __init__.py        app factory, health check
  sm2.py             spaced-repetition algorithm
  auth.py            register / login / logout, token auth decorator
  validation.py      request validation
  ratelimit.py       sliding-window rate limiter
  schema.sql         tables and indexes
  routes/            problems, analytics, stories, applications
  static/index.html  web UI
tests/               pytest suite
scripts/benchmark.py latency benchmark
```
