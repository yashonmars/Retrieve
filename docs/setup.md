# Setup

Run commands from the repository root unless a step says otherwise.

## Backend

1. Create a virtual environment: `python -m venv backend/.venv`.
2. Install packages: `backend/.venv/Scripts/python -m pip install -r backend/requirements.txt`.
3. Copy `backend/.env.example` to `backend/.env`.
4. Set `JWT_SECRET_KEY` to a random secret of at least 32 characters.
5. Create the two Admin accounts: `backend/.venv/Scripts/python -m backend.app.admin_bootstrap`.
6. Start the API: `backend/.venv/Scripts/python -m uvicorn backend.main:app --reload --env-file backend/.env`.

Tables are created and older local databases are migrated when the process starts. The default database file is `backend/findly.db`. Found photos go to `backend/uploads/` unless you change the paths below. Relative paths are resolved from `backend/`.

| Variable | Purpose |
| --- | --- |
| `JWT_SECRET_KEY` | Signs access tokens. Required. At least 32 characters. |
| `JWT_EXPIRE_MINUTES` | Token lifetime. Default `60`. |
| `APP_ENV` | `development` or `production`. Development also allows localhost browser origins. |
| `FRONTEND_ORIGIN` | Browser origin allowed by CORS. Default `http://localhost:3000`. |
| `FINDLY_DATABASE_PATH` | SQLite file. Default `findly.db`. |
| `FINDLY_UPLOAD_DIR` | Photo directory. Default `uploads`. |
| `VISION_API_URL` | Ollama chat endpoint. Default `http://localhost:11434/api/chat`. |
| `VISION_MODEL` | Vision model name. Default `qwen2.5vl:3b`. |
| `VISION_TIMEOUT_SECONDS` | Vision request timeout. Default `60`. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, `SMTP_USE_SSL` | Signup and password-reset email. Empty host means those endpoints return `503`. |

Do not commit `.env`, Admin passwords, or a database that holds real campus data.

## Connect a personal Outlook sender

1. In Microsoft Entra **App registrations**, register Retrieve with support for personal Microsoft accounts. Under **Authentication**, add the **Mobile and desktop applications** platform with `http://localhost` as a redirect URI. Add the delegated Exchange Online permission **SMTP.Send**.
2. Copy the Application (client) ID into `OUTLOOK_CLIENT_ID` in `backend/.env`. Set `SMTP_AUTH_MODE=outlook`, `SMTP_HOST=smtp-mail.outlook.com`, `SMTP_PORT=587`, `SMTP_USE_SSL=false`, and `SMTP_FROM_EMAIL` to the Outlook mailbox. Leave `SMTP_PASSWORD` empty.
3. Install the backend requirements and run `python -m backend.app.services.outlook` from the repository root under the same Windows user that runs FastAPI. Select the sender mailbox in the Microsoft browser prompt and approve sending mail. The backend reuses the encrypted authorization cache in that user's home directory. Run the command again if access is revoked.
4. Restart FastAPI and check delivery using a test signup and password reset. A new host needs its own authorization and supported secure credential storage.

## Frontend

1. `cd frontend`
2. `bun install`
3. `bun run dev`

`frontend/.env.example` lists the two optional variables:

| Variable | Purpose |
| --- | --- |
| `FINDLY_BACKEND_URL` | Where Next.js forwards `/api/*`. Default `http://127.0.0.1:8000`. Server-side only. |
| `NEXT_PUBLIC_API_URL` | Leave empty so the browser stays on the same origin. Set it only when the browser should call the API host directly. |

Campus members register at `/register`, enter the emailed code at `/verify-email`, then sign in at `/login`.

## Tests

```powershell
backend/.venv/Scripts/python -m pytest
```

From `frontend/`: `bun run test`, `bun run lint`, and `bun x tsc --noEmit`.

## Production shape

This project has no hosting config and no CI workflow. A single-writer host can keep SQLite if the disk persists. Set `APP_ENV=production`, a long `JWT_SECRET_KEY`, `FRONTEND_ORIGIN` to the real site origin, and persistent `FINDLY_DATABASE_PATH` and `FINDLY_UPLOAD_DIR`. Set the Next.js `FINDLY_BACKEND_URL` to the API URL. Copy the database file and the upload directory together when you back up. Move to PostgreSQL only with a reviewed migration. Alembic is not set up.

Local preview: set APP_ENV=development and SKIP_SIGNUP_OTP=true in backend/.env and restart FastAPI to allow campus signup and login without a code. These accounts still need to verify their email when preview mode ends.
