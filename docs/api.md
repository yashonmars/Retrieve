# HTTP API

Interactive docs: <http://localhost:8000/docs>. Sign in with `POST /api/auth/login`, copy `access_token`, choose **Authorize**, and send `Bearer <token>`.

The Next.js app proxies `/api/*` to FastAPI. Handlers live in `backend/app/routes/`.

## Authentication

- `POST /api/auth/register` creates an unverified campus account and sends a six-digit code. Returns `503` when SMTP is not configured. If delivery fails after account creation, the verification screen offers a resend action; it never activates the account automatically.
- `POST /api/auth/verify-email` accepts the email and code. Success allows sign-in and triggers a best-effort welcome email.
- `POST /api/auth/resend-verification` sends another code. Codes last 10 minutes, allow five attempts, and can be resent after 60 seconds.
- `POST /api/auth/login` takes portal type `CAMPUS_USER`, `STAFF`, or `ADMIN`.
- `GET /api/auth/me` returns the signed-in profile.
- `POST /api/auth/forgot-password` always answers in the same way when the request is well formed, so it does not reveal whether the email exists. Returns `503` without SMTP.
- `POST /api/auth/reset-password` accepts email, code, and new password. A correct code works once. Five bad attempts lock it. A successful reset invalidates older tokens and sends a best-effort password-change notice.
- Sensitive registration, login, code, reset, and image-analysis routes have per-process account/IP request limits. Code requests also have a 60-second resend cooldown; codes expire after 10 minutes and allow five verification attempts.

## Profile and preferences

- `GET /api/profile` returns the signed-in campus user's name, email, role, affiliation, active state, and email verification state. It never returns a password hash.
- `PATCH /api/profile` updates name and campus affiliation only. Email, role, verification, and active status cannot be changed here.
- `POST /api/profile/password` verifies the current password, hashes the new password, invalidates existing tokens, returns a fresh token for the current browser, and sends a best-effort password-change notice.
- `POST /api/profile/picture` lets any signed-in campus member, Staff member, or Admin upload a JPEG, PNG, or WebP image up to 2 MB. The server checks the file signature and stores the image under the upload directory, not in SQLite.
- `GET /api/profile/picture` returns only the signed-in account's picture. It requires authentication and uses private, no-store caching.
- `DELETE /api/profile/picture` removes the signed-in account's picture. All three picture endpoints reject unauthenticated requests; users cannot read or replace another account's picture.
- `GET` and `PUT /api/profile/notifications` read and update in-app and optional email notification choices. Email defaults off. Event emails contain only a generic sign-in reminder, not item details or ownership evidence.

## Reports

- `POST /api/reports/lost` accepts JSON. Item name and location are required.
- `POST /api/reports/found` accepts multipart form data. Item name and location are required. An optional JPEG, PNG, or WebP image may be up to 4 MB so the complete request fits Vercel's function upload limit.
- `GET /api/reports/my` lists the caller's reports. Optional `type` is `LOST` or `FOUND`.
- `GET /api/reports/{id}` returns a report to its owner, Staff, or Admin. Another campus member receives `404`.
- `GET /api/reports/{id}/image` returns the stored Found photo under the same rule. Missing token is `401`.
- `PATCH /api/reports/{id}` edits the signed-in owner's Lost report using JSON.
- `PATCH /api/reports/{id}/found` edits the signed-in owner's Found report using multipart form data; a replacement image is validated and its old saved AI analysis is cleared.
- Editing returns `409` after a claim or handover exists, or when a report is returned or closed. Match-relevant edits refresh unreviewed suggestions while preserving Staff match decisions.
- `GET /api/reports/duplicates/check?type=LOST&item_name=...` returns safe hints for similar active reports. It does not block a new report.
- Report create/edit accepts optional paired latitude/longitude, accuracy, source, and campus landmark. Device coordinates are never included in live discovery results.

## Live campus discovery

- `GET /api/archive/reports` requires a campus login and supports `q`, `type`, `category`, general `location`, `date_from`, `date_to`, `page`, and `page_size` (up to 50).
- `GET /api/archive/reports/{id}` returns the same privacy-safe details for one active report.
- Discovery does not return reporter names, photos, exact free-text locations, detailed descriptions, brands/models, or coordinates. Users can submit a claim for an active Found report; private claim details go to Staff for review.

`POST /api/ai/analyze-found-item` accepts multipart field `image` and returns suggestions, confidence, and a short-lived `analysis_token`. On create, the form may send that token as `ai_analysis_token` with the same image. FastAPI checks that the token belongs to the signed-in Finder and the same image, then stores the model output apart from the submitted fields. A bad token does not block a manual report.

`POST /api/reports/{id}/analyze-image` analyzes a photo already stored on a Found report. The owner, Staff, or Admin may call it. Lost reports and reports without a supported photo return `422`. Provider failures return `429`, `502`, `503`, or `504`.

Statuses: `OPEN`, `UNDER_REVIEW`, `MATCHED`, `CLAIM_PENDING`, `CLAIMED`, `RETURNED`, `CLOSED`.

## Matches

- `POST /api/reports/{id}/generate-matches` compares one visible report with active reports of the other type, saves suggestions, and returns them by score.
- `GET /api/reports/{id}/matches` reads saved suggestions. Campus users do not see dismissed pairs.
- `GET /api/staff/matches` and `GET /api/admin/matches` list saved suggestions for operators.
- `PATCH /api/staff/matches/{lost_id}/{found_id}` and the Admin twin accept `{"status":"REVIEWED"}` or `{"status":"DISMISSED"}` and an optional `review_note` of up to 300 characters. Legacy `CONFIRMED` is accepted as a review alias.

Each suggestion includes `match_score` (0–100), `match_level`, `reasons`, `matching_method`, `status`, and short previews. The method is `weighted_structured_text_gps_v2`; it uses existing text signals and adds a bounded proximity cue only when both GPS fixes have accuracy at most 1 km. It never returns coordinates and does not prove ownership. Reviewing a pair does not change report status.

## Claims

- `POST /api/claims` accepts `report_id`, an explanation, and optional private `ownership_details`.
- `GET /api/claims/my` returns the caller's claims, including private details.
- `PATCH /api/claims/{id}/evidence` is the claimant's reply to an evidence request.
- `PATCH /api/staff/claims/{id}` and `PATCH /api/admin/claims/{id}` record the human decision.
- `POST /api/staff/claims/{id}/request-evidence` and the Admin twin accept `{"request":"..."}`.

Approval must send `verification_checks` containing `ITEM_SPECIFIC_DETAILS_MATCH` and at least one of `SUPPORTING_EVIDENCE_REVIEWED` or `IN_PERSON_CHECK_COMPLETED`, plus a decision note of at least 10 characters. The claimant must already have provided details or an evidence reply. A second approval on the same report is rejected.

## Staff

Prefix `/api/staff`. Includes `dashboard`, `reports`, `matches`, `claims`, `items`, `handovers`, and `activity`.

Scheduled collection:

- `POST /api/staff/handovers` with `claim_id`, `scheduled_date`, `scheduled_time`, `location`, and optional `internal_notes`
- `PATCH /api/staff/handovers/{id}` to reschedule
- `POST /api/staff/handovers/{id}/confirm` requires `recipient_identity_checked: true` and sets the Found report to `RETURNED`
- `POST /api/staff/handovers/{id}/cancel`
- `POST /api/staff/handovers/{id}/mark-missed`

`POST /api/staff/items/handover` remains for an immediate identity-checked handover. It needs `report_id`, `claim_id`, `recipient_name`, and `recipient_identity_checked: true`. The recipient name must match the claimant account.

Staff analytics: `GET /api/analytics/staff`.
Both dashboards include database-derived totals, confirmed returns, active/pending recoveries, recovery rate, recovered-by-category, and monthly report/return trends. A returned item is counted once using its confirmed handover.

## Admin

Prefix `/api/admin`: `dashboard`, `users`, `staff`, `reports`, `matches`, `claims`, `analytics`, `activity`, `settings`, `email/status`, and `email/test`.

Both fixed Admin roles can read SMTP status and send a test only to their own verified mailbox (three times per hour). The status check tests encrypted connection and authentication. Sanitized test-email outcomes are shown in Admin settings. SMTP credentials and raw provider replies are never returned.

Main Admin only: `/api/admin/admin-management` and `/api/admin/notifications`.

Admin analytics also live at `GET /api/analytics/admin`.
`GET /api/ai/status` is available to Staff/Admin to check whether Ollama is reachable and the configured model is installed. It does not reveal the service URL. Vision remains optional.

## Notifications and recognition

Private, for the signed-in account:

- `GET /api/notifications`
- `GET /api/notifications/unread-count`
- `PATCH /api/notifications/{id}/read`
- `POST /api/notifications/read-all`

Users can control in-app and optional email groups in profile settings. Optional event mail is best-effort, de-duplicated, and uses safe generic templates; SMTP failure does not interrupt recovery operations. Essential verification, reset, and password-security emails are not controlled by these preferences. Public notices are a separate list managed by Main Admin and read from `GET /api/notifications/active`. SMS and push are not implemented.

Recognition: `GET /api/recognition/me` and `GET /api/recognition/badges`.

Unauthorized Staff or Admin calls receive `403`.
