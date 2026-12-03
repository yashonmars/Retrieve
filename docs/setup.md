# Setup

Run commands from the repository root unless a step says otherwise.

## Backend

1. Create a virtual environment: `python -m venv backend/.venv`.
2. Install runtime and development packages: `backend/.venv/Scripts/python -m pip install -r backend/requirements-dev.txt`.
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
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, `SMTP_FROM_NAME`, `SMTP_USE_TLS`, `SMTP_USE_SSL`, `SMTP_TIMEOUT`, `SMTP_ENABLED` | Signup verification, password reset, account-security, and optional event email. Credentials are server-only. |
| `SKIP_SIGNUP_OTP` | Development preview only. Production ignores this switch and always requires signup email verification. |

Do not commit `.env`, Admin passwords, or a database that holds real campus data.

### Gmail SMTP

The dedicated Retrieve Gmail sender is `retrieve.lostfound@gmail.com`. Enable 2-Step Verification and create a Google App Password. Use `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, the sender address for `SMTP_USERNAME` and `SMTP_FROM_EMAIL`, the App Password as `SMTP_PASSWORD`, and `SMTP_USE_TLS=true` with `SMTP_USE_SSL=false`. Never use the normal Gmail sign-in password. Put credentials only in `backend/.env` or the backend secret manager. See [SMTP setup](smtp-setup.md) for the Admin status panel and real delivery test command.

## Connect an email sender

1. Configure an SMTP sender mailbox. For Outlook OAuth, in Microsoft Entra **App registrations**, register Retrieve with support for personal Microsoft accounts. Under **Authentication**, add the **Mobile and desktop applications** platform with `http://localhost` as a redirect URI. Add the delegated Exchange Online permission **SMTP.Send**.
2. Copy the Application (client) ID into `OUTLOOK_CLIENT_ID` in `backend/.env`. Set `SMTP_AUTH_MODE=outlook`, `SMTP_HOST=smtp-mail.outlook.com`, `SMTP_PORT=587`, `SMTP_USE_SSL=false`, and `SMTP_FROM_EMAIL` to the Outlook mailbox. Leave `SMTP_PASSWORD` empty.
3. Install the backend requirements and run `python -m backend.app.services.outlook` from the repository root under the same Windows user that runs FastAPI. Select the sender mailbox in the Microsoft browser prompt and approve sending mail. The backend reuses the encrypted authorization cache in that user's home directory. Run the command again if access is revoked.
4. Restart FastAPI and check delivery using a test signup and password reset. A new host needs its own authorization and supported secure credential storage. The same SMTP service can send optional account-update emails when a user enables them in profile settings.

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

`backend/requirements.txt` contains runtime packages. The dev file adds pytest, Pylint, and Starlette's `httpx2` test client dependency. From the repository root, `python -m pip install -r requirements.txt` is a shortcut for the development install.

## Tests

```powershell
backend/.venv/Scripts/python -m pytest
```

From `frontend/`: `bun run test`, `bun run lint`, and `bun x tsc --noEmit`.

## Production shape

See [deployment guide](deployment.md). Production requires a separately reachable FastAPI service, persistent storage for SQLite and uploads, HTTPS, exact frontend CORS origin, and SMTP configuration for OTP email. Ollama is optional; if the remote API host cannot reach the configured Ollama service, manual Found reporting still works.
