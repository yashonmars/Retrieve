# Architecture

## Request flow

```text
Browser
  Next.js pages in frontend/
  same-origin requests to /api/*
       |
       v
Vercel project routing (vercel.json)
  /api/*, /docs, /openapi.json -> FastAPI backend service
  all other pages -> Next.js frontend service
       |
       v
FastAPI (backend/main.py)
  authentication, role checks, and Pydantic validation
  |-- SQLAlchemy -> Neon PostgreSQL in Vercel / SQLite locally
  |-- private image routes -> Vercel Blob in Vercel / disk locally
  `-- optional Ollama call for found-item vision suggestions
```

Vercel Services builds the frontend and backend together as one deployment. Local development keeps the existing Next.js rewrite to `FINDLY_BACKEND_URL` (default `http://127.0.0.1:8000`).

## Code map

| Path | Responsibility |
| --- | --- |
| `frontend/app/` | Next.js page routes. |
| `frontend/components/` | Shared forms, dashboards, and page shells. |
| `frontend/lib/api.ts` | Same-origin API client and shared types. |
| `backend/main.py` | FastAPI app, CORS, router registration, and health endpoint. |
| `backend/app/models.py` | SQLAlchemy database tables and constraints. |
| `backend/app/schemas.py` | Request and response validation. |
| `backend/app/auth.py` | Password hashing, JWT validation, and role checks. |
| `backend/app/database.py` | Database URL, SQLAlchemy engine, sessions, and startup initialization. |
| `backend/app/image_storage.py` | Local disk and private Vercel Blob storage helpers. |
| `backend/app/routes/` | HTTP routes for accounts, reports, Staff, Admin, claims, and other features. |
| `backend/app/services/` | Matching, vision, email, audit, and notification logic. |

## Roles and privacy

Stored roles are `CAMPUS_USER`, `STAFF`, `MAIN_ADMIN`, and `SECONDARY_ADMIN`. Loster and Finder are actions taken by one campus account. Staff and Admin routes check roles in FastAPI; hiding a page in Next.js is not the security boundary.

Report photos and profile pictures use private Blob objects on Vercel. The database stores only the Blob pathname. A signed-in FastAPI route checks account/report access before returning image bytes. The browser does not receive a public Blob URL. Local development uses files under `backend/uploads/`.

Public campus discovery omits reporter identity, detailed descriptions, exact free-text location, coordinates, and photographs. Private ownership evidence is available only to the claimant and authorized Staff/Admin routes.

## Database

The SQLAlchemy models define `users`, `reports`, `notification_preferences`, `report_ai_analyses`, `match_reviews`, `ownership_claims`, `item_handovers`, `user_notifications`, `platform_notifications`, `user_recognitions`, `platform_settings`, and `activity_logs`.

Local development uses SQLite and retains the existing additive startup migration helpers. Production uses the Vercel Neon `DATABASE_URL`; on its first startup the API creates tables from the current models. The local SQLite file is not copied to Neon automatically. There is no Alembic migration history.

```mermaid
erDiagram
    USERS ||--o{ REPORTS : submits
    USERS ||--o| NOTIFICATION_PREFERENCES : configures
    USERS ||--o{ USER_NOTIFICATIONS : receives
    REPORTS ||--o| REPORT_AI_ANALYSES : suggests
    REPORTS ||--o{ MATCH_REVIEWS : participates
    REPORTS ||--o{ OWNERSHIP_CLAIMS : receives
    OWNERSHIP_CLAIMS ||--o| ITEM_HANDOVERS : schedules
    USERS ||--o{ OWNERSHIP_CLAIMS : claims
    USERS ||--o{ ACTIVITY_LOGS : performs
```

Found images accept JPEG, PNG, or WebP up to 4 MB, leaving room for multipart overhead under Vercel's request limit. Profile pictures accept those formats up to 2 MB. Neither image type is stored inside PostgreSQL.

## Trust boundaries

- JWT, SMTP, and database credentials are server-side environment variables.
- Browser calls stay on the same site origin; Vercel routes `/api/*` to FastAPI.
- The AI and matching systems suggest information only. Staff verify ownership and confirm handovers.
- Vercel Blob is private; image routes check the signed-in user's authorization on every request.
