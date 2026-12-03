# Retrieve docs

Read these in order when you are new to the repository.

- [Setup](setup.md) — install, environment variables, and how to run both processes
- [SMTP setup](smtp-setup.md) — Gmail App Password, SMTP test, and email-security behavior
- [Architecture](architecture.md) — processes, roles, data, and trust boundaries
- [Workflows](workflows.md) — routes for reports, matches, claims, handovers, and notifications
- [HTTP API](api.md) — the endpoints the UI calls
- [Deployment](deployment.md) — the separate frontend/API hosting and storage requirements
- [Sustainability](sustainability.md) — measured recovery definitions and SDG mapping
- [Verification](verification.md) — commands and genuine results from the latest checks
- [Limitations](limitations.md) — deployment limits and possible next improvements

When the written API and the running service disagree, trust <http://localhost:8000/docs>. The handlers live in `backend/app/routes/`.
