
# Workflows

## Campus member

| Step | URL |
| --- | --- |
| Register | `/register` |
| Enter the email code | `/verify-email` |
| Sign in | `/login` |
| All of my reports | `/campus/dashboard` |
| Report a lost item | `/loster/report` |
| My lost reports | `/loster` and `/loster/reports` |
| Report a found item | `/finder/report` |
| My found reports | `/finder` and `/finder/reports` |
| One report | `/reports/{id}` |
| Private notifications | `/notifications` |
| Reset password | `/forgot-password` |

`/loster/dashboard` and `/finder/dashboard` redirect to `/loster` and `/finder`. `/dashboard` sends a signed-in person to the campus, Staff, or Admin home for their role.

A Found report can include a file or a camera photo. The form may ask the API to suggest category, color, brand, and description. The Finder edits those fields before submit. The saved report stores the person's values. Vision output is stored beside them.

There is no public search of live reports. Staff and Admin can search operational lists. People edit their profile only by what the account already shows. Profile update is not implemented. Editing a submitted report is not implemented.

## Possible matches

From a report the owner, Staff, or Admin may refresh suggestions. The API compares that report with active reports of the opposite type and stores the pairs. Campus users do not see pairs Staff dismissed.

Staff or Admin mark a pair `REVIEWED` or `DISMISSED`. That review does not change report status and does not decide ownership.

## Ownership claim

A campus member opens a Found report and submits a claim with an explanation and private details. Staff or Admin can ask for more information. The claimant replies on the same claim.

Approval requires all of the following:

- the claimant provided ownership details or a reply to an evidence request
- reviewer checks include `ITEM_SPECIFIC_DETAILS_MATCH`
- reviewer checks include `SUPPORTING_EVIDENCE_REVIEWED` or `IN_PERSON_CHECK_COMPLETED`
- a decision note of at least 10 characters
- no other claim on that report is already approved

## Handover

Staff schedule a collection at `/staff/handovers` for an approved claim: date, time, and location. The claimant gets a private notification. Staff can reschedule, cancel, or mark the appointment missed.

Confirming the handover requires the identity checkbox. That action records the return and sets the Found report to `RETURNED`. The Finder can then earn a recognition badge.

`/staff/items` redirects to `/staff/handovers`. The older immediate endpoint `POST /api/staff/items/handover` still works for clients that call it.

## Staff and Admin homes

Staff: `/staff`, `/staff/reports`, `/staff/matches`, `/staff/claims`, `/staff/handovers`, `/staff/analytics`, `/staff/activity`.

Admin: `/admin` and the sections under it. Main Admin also has `/admin/admin-management` and `/admin/notifications`.

`/staff/login` redirects to `/staff-login`. `/staff/register` redirects to `/staff-login` because Staff cannot self-register. `/admin/login` redirects to `/admin-login`.

## Notifications

Private notifications belong to one account: new matches, claim updates, and handover changes. Public notices are a separate list managed by Main Admin and read from `GET /api/notifications/active`. Email, SMS, and push are not sent for those events. Email is used for signup codes and password reset when SMTP is configured.
