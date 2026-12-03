# Architecture

```text
Browser
  Next.js pages in frontend/app
  same-origin /api requests
        │
        ▼
Next.js rewrite (frontend/next.config.ts)
        │
        ▼
FastAPI (backend/main.py)
  role checks and Pydantic validation
  ├── SQLAlchemy  →  SQLite
  ├── image routes →  upload directory
  └── optional Ollama HTTP call for vision suggestions
```

This is one modular API plus one web app. There is no separate worker, queue, or hosted database.

## Code map

| Path | What it owns |
| --- | --- |
| `frontend/app/` | Routes. Each `page.tsx` is a URL. |
| `frontend/components/` | Shared UI. Shells, forms, dashboards. |
| `frontend/lib/api.ts` | Browser API client and shared types. |
| `frontend/lib/ai-suggestions.ts` | Client helpers for vision suggestions. |
| `frontend/lib/archive-data.ts` | Labeled sample items for the public archive. |
| `backend/main.py` | App, CORS, router registration, `/api/health`. |
| `backend/app/models.py` | SQLAlchemy tables. |
| `backend/app/schemas.py`, `schemas_ai.py` | Request and response models. |
| `backend/app/auth.py` | Passwords, JWT, role dependencies. |
| `backend/app/database.py` | Engine, startup schema, lightweight migrations. |
| `backend/app/routes/` | One module per area: auth, profile, archive, reports, matches, claims, staff, admin, ai, notifications, recognition, analytics. |
| `backend/app/services/` | Work that is not HTTP: matching, vision, email, audit, claim checks, notifications. |
| `backend/tests/` | API tests against a temporary SQLite database. |

`/archive` is a designed preview of sample items. Authenticated live discovery is at `/campus/discover` and uses a separate privacy-safe API response.

## Roles

Stored roles are `CAMPUS_USER`, `STAFF`, `MAIN_ADMIN`, and `SECONDARY_ADMIN`.

Loster and Finder are not roles. They are the Lost and Found actions of one campus account. Affiliation on that account is `STUDENT`, `FACULTY`, `HOUSEKEEPING`, or `OTHER`.

`ADMIN` is only the sign-in portal. FastAPI accepts it for the two Admin roles. A database check binds those roles to two addresses, and a unique index allows one row for each:

- Main Admin: `yashonmars@gmail.com`
- Secondary Admin: `omyadav120910@gmail.com`

Public `POST /api/auth/register` cannot create Staff or Admin accounts. Admin provisions Staff. Main Admin can activate or deactivate the Secondary Admin. Main Admin owns public notices and admin management. Both Admins can do routine platform work.

Every `/api/staff/*` and `/api/admin/*` handler checks the role on the server. A matching Next.js page is not enough.

## Data

SQLAlchemy models are the schema. Startup adds missing columns on an existing local file and does not delete rows. There is no Alembic history.

Important tables:

| Table | Holds |
| --- | --- |
| `users` | Account, password hash, role, affiliation, active flag, and a profile-picture file name. |
| `reports` | Lost or Found report, optional latitude/longitude/accuracy, manual or device source, and general campus landmark. The SQLite type/date columns are `report_type` and `item_date`. |
| `notification_preferences` | Per-user in-app and optional email categories; email choices start disabled. |
| `report_ai_analyses` | Saved vision output, separate from the fields the person submitted. |
| `match_reviews` | A suggested Lost/Found pair, score, reasons, and Staff/Admin review. |
| `ownership_claims` | A claim on a Found report, private details, reviewer checks, evidence request. |
| `item_handovers` | Scheduled or completed collection by Staff. |
| `user_notifications` | Private in-app messages for one account. |
| `platform_notifications` | Public notices from Main Admin. |
| `user_recognitions` | Finder badge after a confirmed return. |
| `platform_settings` | Non-secret switches such as whether campus registration is open. |
| `activity_logs` | Short audit lines. No bearer tokens. |

## Main relationships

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

Report statuses are `OPEN`, `UNDER_REVIEW`, `MATCHED`, `CLAIM_PENDING`, `CLAIMED`, `RETURNED`, and `CLOSED`. New reports start at `OPEN`. Only a confirmed handover marks the Found report `RETURNED`.

Found images are JPEG, PNG, or WebP, up to 5 MB, stored under the upload directory. `GET /api/reports/{id}/image` serves a photo to the report owner, Staff, or Admin. Profile pictures are JPEG, PNG, or WebP, up to 2 MB, stored separately under `uploads/profile_pictures/`; their endpoint only serves the signed-in account's picture.

Passwords are hashed. They are not part of API responses. Private claim details are returned only to the claimant and to Staff or Admin claim endpoints. Do not store ID numbers or ID document copies.

## Trust boundaries

- The JWT secret, SMTP password, and vision settings exist only in the backend environment.
- The browser receives an access token and sends it to `/api/*`.
- Vision runs inside FastAPI. The model is not called from the browser.
- Matching is a local comparison (`weighted_structured_text_v1`). It does not call the vision model again. A saved analysis can add extra signals when its confidence is high enough.
- A match score is a similarity from 0 to 100. It is not an ownership probability.
