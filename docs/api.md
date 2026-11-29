# HTTP API

Interactive docs: <http://localhost:8000/docs>. Sign in with `POST /api/auth/login`, copy `access_token`, choose **Authorize**, and send `Bearer <token>`.

The Next.js app proxies `/api/*` to FastAPI. Handlers live in `backend/app/routes/`.

## Authentication

- `POST /api/auth/register` creates an unverified campus account and sends a six-digit code. Returns `503` when SMTP is not configured.
- `POST /api/auth/verify-email` accepts the email and code. Success allows sign-in.
- `POST /api/auth/resend-verification` sends another code. Codes last 10 minutes, allow five attempts, and can be resent after 60 seconds.
- `POST /api/auth/login` takes portal type `CAMPUS_USER`, `STAFF`, or `ADMIN`.
- `GET /api/auth/me` returns the signed-in profile.
- `POST /api/auth/forgot-password` always answers in the same way when the request is well formed, so it does not reveal whether the email exists. Returns `503` without SMTP.
- `POST /api/auth/reset-password` accepts email, code, and new password. A correct code works once. Five bad attempts lock it. A successful reset invalidates older tokens for that account.

## Reports

- `POST /api/reports/lost` accepts JSON. Item name and location are required.
- `POST /api/reports/found` accepts multipart form data. Item name and location are required. An optional JPEG, PNG, or WebP image may be up to 5 MB.
- `GET /api/reports/my` lists the caller's reports. Optional `type` is `LOST` or `FOUND`.
- `GET /api/reports/{id}` returns a report to its owner, Staff, or Admin. Another campus member receives `404`.
- `GET /api/reports/{id}/image` returns the stored Found photo under the same rule. Missing token is `401`.

`POST /api/ai/analyze-found-item` accepts multipart field `image` and returns suggestions, confidence, and a short-lived `analysis_token`. On create, the form may send that token as `ai_analysis_token` with the same image. FastAPI checks that the token belongs to the signed-in Finder and the same image, then stores the model output apart from the submitted fields. A bad token does not block a manual report.

`POST /api/reports/{id}/analyze-image` analyzes a photo already stored on a Found report. The owner, Staff, or Admin may call it. Lost reports and reports without a supported photo return `422`. Provider failures return `429`, `502`, `503`, or `504`.

Statuses: `OPEN`, `UNDER_REVIEW`, `MATCHED`, `CLAIM_PENDING`, `CLAIMED`, `RETURNED`, `CLOSED`.

## Matches

- `POST /api/reports/{id}/generate-matches` compares one visible report with active reports of the other type, saves suggestions, and returns them by score.
- `GET /api/reports/{id}/matches` reads saved suggestions. Campus users do not see dismissed pairs.
- `GET /api/staff/matches` and `GET /api/admin/matches` list saved suggestions for operators.
- `PATCH /api/staff/matches/{lost_id}/{found_id}` and the Admin twin accept `{"status":"REVIEWED"}` or `{"status":"DISMISSED"}` and an optional `review_note` of up to 300 characters. Legacy `CONFIRMED` is accepted as a review alias.

Each suggestion includes `match_score` (0–100), `match_level`, `reasons`, `matching_method`, `status`, and short previews. The method name is `weighted_structured_text_v1`. Reviewing a pair does not change report status.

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

## Admin

Prefix `/api/admin`: `dashboard`, `users`, `staff`, `reports`, `matches`, `claims`, `analytics`, `activity`, `settings`.

Main Admin only: `/api/admin/admin-management` and `/api/admin/notifications`.

Admin analytics also live at `GET /api/analytics/admin`.

## Notifications and recognition

Private, for the signed-in account:

- `GET /api/notifications`
- `GET /api/notifications/unread-count`
- `PATCH /api/notifications/{id}/read`
- `POST /api/notifications/read-all`

Public notices: `GET /api/notifications/active`.

Recognition: `GET /api/recognition/me` and `GET /api/recognition/badges`.

Unauthorized Staff or Admin calls receive `403`.
