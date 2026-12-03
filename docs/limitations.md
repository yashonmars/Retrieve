# Current limitations and next improvements

## Current limits

- The public `/archive` is a sample presentation page. Live data is available to signed-in campus users at `/campus/discover`.
- GPS is captured only after a user presses the browser button. It is optional, may be inaccurate, and is not proof of where an item was found. The matching signal is coarse and coordinates are not exposed in discovery.
- Email notifications are best-effort. They use a small in-process worker, not a durable queue; a process crash can drop an email while leaving the in-app event and core recovery action intact. The operational delivery log is in memory and clears on restart; Admin test-email events are stored in the SQLite audit log.
- The basic rate limiter is per process. A multi-worker or multi-instance service needs shared rate-limit storage and trusted proxy configuration.
- SQLite and the local upload folder need a persistent single-writer host. There is no Alembic migration history, so back up the database before upgrades.
- Ollama is optional and must be network-reachable from FastAPI. Real model output and SMTP delivery are external dependencies, not guaranteed by local unit tests.
- Ownership verification remains a human Staff task. The AI and matching score cannot approve ownership or handover.
- This project has unit/API tests but no automated end-to-end browser test suite or saved genuine screenshots for this milestone.

## Reasonable next improvements

1. Add browser end-to-end tests for signup/OTP, report creation and editing, discovery, claim submission, and Staff handover.
2. Use a managed database and object storage before scaling beyond one API writer.
3. Replace in-process email delivery and rate limits with durable/shared services.
4. Confirm campus landmarks with the university operations team and keep the list configurable.
5. Run a documented accessibility review and collect real feedback before changing workflows.
6. Evaluate the chosen Ollama model using a consented, labeled image set before describing its accuracy.
