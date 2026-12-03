# Production deployment guide

Retrieve uses two services in production: a Next.js web app and a FastAPI API. A working Vercel frontend alone does not provide login or report storage.

## 1. Deploy the API

Build the backend container from the repository root. It installs only the runtime dependencies from `backend/requirements.txt`:

```sh
docker build -f backend/Dockerfile -t retrieve-api .
```

Run it with a persistent volume mounted at `/data` and these server-side values:

```text
APP_ENV=production
JWT_SECRET_KEY=<private random value, at least 32 characters>
FRONTEND_ORIGIN=https://retrieve.vercel.app
FINDLY_DATABASE_PATH=/data/retrieve.db
FINDLY_UPLOAD_DIR=/data/uploads
SMTP_HOST=<SMTP hostname>
SMTP_PORT=587
SMTP_USERNAME=<sender username>
SMTP_PASSWORD=<sender app password or credential>
SMTP_FROM_EMAIL=<verified sender address>
SMTP_FROM_NAME=Retrieve
SMTP_USE_TLS=true
SMTP_USE_SSL=false
SMTP_TIMEOUT=15
SMTP_ENABLED=true
SKIP_SIGNUP_OTP=false
```

Use the hosting provider's secret manager for credentials. Do not place secrets in the Dockerfile, Git, or frontend environment. Mount a persistent disk: the SQLite database and uploaded photos must survive deploys and restarts. Use a single API writer/worker with SQLite. For a simple consistent backup, stop the API, copy `/data/retrieve.db` and `/data/uploads` together, then restart it. A live backup should use SQLite's backup API rather than copying the database file while it is being written. Test restoring a backup before using real campus records.

The API health check is `GET /api/health`. FastAPI docs are `/docs`; protect or disable them at the hosting layer if the deployment policy requires it. The bootstrap command for the fixed two Admin identities must run once against the persistent database, interactively and using secrets that are not committed.

Email OTP is required in production. The `SKIP_SIGNUP_OTP=true` switch is ignored when `APP_ENV=production`. SMTP must be configured before public registration or password reset can deliver codes. Email notification preferences are optional and default off.

Ollama is optional. If the deployed API can securely reach an Ollama endpoint, set `VISION_API_URL`, `VISION_MODEL`, and `VISION_TIMEOUT_SECONDS`. Otherwise Found reports still work manually; the Staff/Admin AI status endpoint will show the service unavailable without revealing its URL.

## 2. Deploy the frontend to Vercel

1. Import the Git repository and set **Root Directory** to `frontend`.
2. Keep the Next.js framework preset. Use `bun run build` as the build command if Vercel does not detect it automatically.
3. Add server-side environment variable `FINDLY_BACKEND_URL` with the API's public HTTPS base URL, for example `https://retrieve-api.example.com`.
4. Leave `NEXT_PUBLIC_API_URL` empty so browser requests stay on the site origin and Next.js proxies `/api/*` to FastAPI.
5. Add the final Vercel site origin to backend `FRONTEND_ORIGIN`, redeploy both services, and test signup, email OTP, login, image upload, and health through the site.

Only the frontend is deployed by Vercel's Next.js project. It does not host the FastAPI process, the SQLite database, uploaded files, SMTP service, or Ollama.

## 3. HTTPS, CORS, and data

- Use HTTPS on the public web and API addresses. Browser camera and geolocation permissions require a secure context (localhost is the development exception).
- Set one exact `FRONTEND_ORIGIN` value. Do not use `*` with credentials.
- SQLite and local file uploads require durable disk. Ephemeral serverless disks are not suitable for report records or images.
- Current ORM changes use the project's SQLite startup migration helper, which adds fields and creates new tables without deleting rows. There is no Alembic migration history; make a database backup before every upgrade.
- This is a small-project deployment shape. Before horizontal scaling, use shared rate-limit storage, a managed relational database and object storage for images.

## Local production-shaped check

From the repository root, set a private test JWT secret and start the backend with a temporary database path. In a second terminal, build the frontend with `FINDLY_BACKEND_URL` pointed at that API. Never use production credentials in a local `.env` committed to Git.
