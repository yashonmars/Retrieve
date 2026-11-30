# Retrieve

Retrieve is the Bennett University lost-and-found portal. Campus members report items they lost or found. Lost & Found Office Staff review possible matches, ownership claims, and in-person handovers. Two fixed Admin accounts manage the platform.

The browser never decides who owns an item. Match scores and optional vision suggestions are hints. Staff confirm identity before a return is recorded.

## Layout

```text
frontend/     Next.js App Router UI (TypeScript, React, Bun)
backend/      FastAPI API, SQLAlchemy models, SQLite
  app/routes/       HTTP handlers
  app/services/     matching, vision, email, claims, notifications
  tests/            pytest suite
docs/         Setup, architecture, workflows, and API
```

The UI calls `/api/*` on the same origin. Next.js forwards those requests to FastAPI. Photos live in an upload directory. Report rows store a reference, not the file bytes. SQLite is created on API startup.

Generated files stay out of the tree: `backend/.venv/`, `frontend/node_modules/`, `frontend/.next/`, `backend/findly.db`, and `backend/uploads/`.

## Requirements

- Python 3.11 or newer
- [Bun](https://bun.sh) 1.4 or newer
- Optional: [Ollama](https://ollama.com) with `qwen2.5vl:3b` for Found-item photo suggestions
- Optional: SMTP, if signup verification and password reset must send real email

Python dependencies are listed in `backend/requirements.txt`. The root `requirements.txt` includes that file so `pip install -r requirements.txt` from the repository root works. Frontend dependencies are in `frontend/package.json`.

## Setup

From the repository root:

```powershell
python -m venv backend/.venv
backend/.venv/Scripts/python -m pip install -r backend/requirements.txt
copy backend\.env.example backend\.env
backend/.venv/Scripts/python -m backend.app.admin_bootstrap
backend/.venv/Scripts/python -m uvicorn backend.main:app --reload --env-file backend/.env
```

Set `JWT_SECRET_KEY` in `backend/.env` to a private random value of at least 32 characters before the API starts. The bootstrap command prompts for the two Admin names and passwords. Do not commit `.env` or those passwords.

In a second terminal:

```powershell
cd frontend
bun install
bun run dev
```

Open <http://localhost:3000>. API health is <http://localhost:8000/api/health>. Interactive API docs are <http://localhost:8000/docs>.

Leave `NEXT_PUBLIC_API_URL` empty in local development. The Next.js rewrite uses `FINDLY_BACKEND_URL`, which defaults to `http://127.0.0.1:8000`. See [docs/setup.md](docs/setup.md).

## Sign-in

| Who | Sign in | After sign-in |
| --- | --- | --- |
| Campus member (student, faculty, staff worker, other) | `/login` | `/campus/dashboard` |
| Lost & Found Office Staff | `/staff-login` | `/staff` |
| Platform Admin | `/admin-login` | `/admin` |

One campus account submits both Lost reports (`/loster`) and Found reports (`/finder`). Public registration creates campus accounts only. Admin creates Staff at `/admin/staff`. Stored roles are `CAMPUS_USER`, `STAFF`, `MAIN_ADMIN`, and `SECONDARY_ADMIN`. The Admin form sends portal type `ADMIN`, which is not a stored role.

Main Admin is `yashonmars@gmail.com`. Secondary Admin is `omyadav120910@gmail.com`. Those addresses are reserved in the database.

## Tests

```powershell
backend/.venv/Scripts/python -m pytest
```

`pyproject.toml` puts the repository root on `PYTHONPATH` and collects `backend/tests`.

From `frontend/`:

```powershell
bun run test
bun run lint
bun x tsc --noEmit
```

## Docs

- [Setup](docs/setup.md)
- [Architecture](docs/architecture.md)
- [Workflows](docs/workflows.md)
- [HTTP API](docs/api.md)

FastAPI role checks are the authorization boundary. Page guards in the browser only choose where to send someone.

The Next.js frontend may be hosted on Vercel, but login, signup, and other live features also need a separately hosted FastAPI backend. Set Vercel's server-side `FINDLY_BACKEND_URL` to that backend's public HTTPS base URL. On the backend, set a long `JWT_SECRET_KEY`, `APP_ENV=production`, `FRONTEND_ORIGIN` to the frontend's exact origin, and persistent database and upload paths. Configure SMTP if signup verification is enabled. To temporarily allow signup without email codes, set `SKIP_SIGNUP_OTP=true` on the backend and set it back to `false` when email verification is ready.
