# Production deployment guide

Retrieve can run its Next.js frontend and FastAPI backend in one Vercel project with Vercel Services. Vercel Services is currently in beta. The connected Vercel project already has Neon and a private Blob store connected; the application now uses both. Usage is subject to Vercel, Neon, and Blob plan limits.

## What the deployment uses

- Frontend: Next.js service from `frontend/`.
- Backend: FastAPI service from `backend/`, entry point `main:app`.
- Python runtime: 3.13, selected in `backend/.python-version`.
- Database: Neon PostgreSQL using the connected `DATABASE_URL`.
- Images: private Vercel Blob using `BLOB_STORE_ID` and Vercel's runtime OIDC credentials.
- Public URLs: `/` and page routes go to Next.js. `/api/*`, `/docs`, `/redoc`, and `/openapi.json` go to FastAPI.

## Vercel project settings

1. In the `retrieve` Vercel project, open **Settings → Build and Deployment**.
2. Set **Root Directory** to the repository root (`.` or blank), not `frontend`.
3. Set the Framework Preset to **Services** if Vercel asks. Keep automatic Git deployments enabled for `main`.
4. Keep the connected Neon database and private Blob store attached to the `retrieve` project for Production.
5. Add these backend environment variables to **Production**. Add the same database/storage settings to Preview only after making separate Neon and Blob stores/branches for Preview.

```text
APP_ENV=production
FRONTEND_ORIGIN=https://retrievelostfound.vercel.app
JWT_SECRET_KEY=<random private value at least 32 characters long>
DATABASE_URL=<provided by the connected Neon integration>
BLOB_STORE_ID=<provided by the connected private Blob store>
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USERNAME=retrieve.lostfound@gmail.com
SMTP_PASSWORD=<Google App Password for the sender account>
SMTP_FROM_EMAIL=retrieve.lostfound@gmail.com
SMTP_FROM_NAME=Retrieve
SMTP_USE_TLS=true
SMTP_USE_SSL=false
SMTP_TIMEOUT=15
SMTP_ENABLED=true
SKIP_SIGNUP_OTP=false
```

Neon and Blob variables are supplied by their Vercel integrations; do not copy or paste their secret values into source files. Generate a new random JWT secret and store it as an encrypted Vercel variable. SMTP is separate from Neon and Blob; OTP will not arrive until valid Gmail SMTP credentials are configured.

The browser camera and geolocation APIs need the HTTPS Vercel URL. Ollama is optional and needs a remotely reachable vision service; without it, manual report entry still works.

## Database initialization and existing records

The API creates missing tables in Neon from the current SQLAlchemy models at first startup. It does not copy data from `backend/findly.db`, and local SQLite startup migrations are intentionally not run on PostgreSQL. Therefore, a new Neon database starts with no campus accounts, reports, or Admin accounts. Do not claim the old laptop database is in production.

Before Admin login, provision the two fixed Admin accounts against the Neon database with the existing interactive bootstrap command. Run it from a trusted local terminal with production `DATABASE_URL` and a private temporary `JWT_SECRET_KEY` loaded from Vercel's environment, then choose strong passwords at the prompts:

```powershell
python -m backend.app.admin_bootstrap
```

Do not put Admin passwords or a production database URL in Git. Normal campus users can then register through the website once SMTP is configured.

## Deploy and verify

After the code is pushed to the connected `main` branch, Vercel builds both services and assigns one deployment URL. Confirm the deployment is **Ready**, then check:

- `https://retrievelostfound.vercel.app/api/health`
- `https://retrievelostfound.vercel.app/docs`
- sign-up email OTP after SMTP is set
- sign-in, report creation, and protected image upload/read after Neon and Blob settings are available

The frontend alone being Ready is not enough. The API service must build, its health route must respond, and required runtime environment variables must be present.

### Current deployment check

The production deployment builds successfully, but the FastAPI service currently returns HTTP 500 before serving routes. Its Vercel runtime log reports `ImportError: cannot import name 'vc_handler' from 'vercel_runtime.vc_init'`. This was reproduced with both Python 3.12 and 3.13, so changing the app's Python version did not resolve it. The failure occurs in Vercel's generated Python handler before Retrieve application code starts. Treat the API as unavailable until a later runtime deployment fixes this or the backend is moved to a compatible host. Do not use signup, login, OTP, report creation, or photo upload against this deployment while the health check is failing.

## Important limits and safety

- Vercel request bodies are limited to 4.5 MB. Found photos are capped at 4 MB so multipart overhead fits below that limit.
- Private Blob files are always read through authorized FastAPI endpoints. Do not change this store to public.
- Preview and Production should not share real user databases or photos. Use separate Neon branches and Blob stores before enabling previews that can write data.
- Neon/Blob free tiers have quotas; Vercel Functions and Services also have plan limits. Check current account usage before promoting the portal for campus-wide use.
- Back up Neon and Blob data using their provider tools before risky schema changes. There is no Alembic migration history yet.
- This guide does not claim the SMTP provider, Admin bootstrap, or live deployment is complete unless those steps have actually been performed.
