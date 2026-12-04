"""FastAPI app setup for Retrieve. Route handlers live in app/routes/."""

from contextlib import asynccontextmanager
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

if __package__:
    from .app.auth import get_jwt_expire_minutes, get_jwt_secret
    from .app.database import engine, initialize_database
    from .app.image_storage import UPLOAD_ROOT
    from .app.routes.auth import router as auth_router
    from .app.routes.ai import report_router as report_ai_router, router as ai_router
    from .app.routes.reports import router as reports_router
    from .app.routes.matches import router as matches_router
    from .app.routes.admin import public_notifications_router, router as admin_router
    from .app.routes.claims import router as claims_router
    from .app.routes.staff import router as staff_router
    from .app.routes.notifications import router as notifications_router
    from .app.routes.recognition import router as recognition_router
    from .app.routes.analytics import router as analytics_router
    from .app.routes.profile import router as profile_router
    from .app.routes.archive import router as archive_router
else:
    # Vercel's backend service root is backend/, where `main:app` imports the
    # `app` package directly. Local `uvicorn backend.main:app` keeps package imports.
    from app.auth import get_jwt_expire_minutes, get_jwt_secret
    from app.database import engine, initialize_database
    from app.image_storage import UPLOAD_ROOT
    from app.routes.auth import router as auth_router
    from app.routes.ai import report_router as report_ai_router, router as ai_router
    from app.routes.reports import router as reports_router
    from app.routes.matches import router as matches_router
    from app.routes.admin import public_notifications_router, router as admin_router
    from app.routes.claims import router as claims_router
    from app.routes.staff import router as staff_router
    from app.routes.notifications import router as notifications_router
    from app.routes.recognition import router as recognition_router
    from app.routes.analytics import router as analytics_router
    from app.routes.profile import router as profile_router
    from app.routes.archive import router as archive_router


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Check configuration and initialize the configured database at startup."""
    get_jwt_secret()
    get_jwt_expire_minutes()
    initialize_database(engine)
    UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(
    title="Retrieve API",
    description="Campus reports, separate Staff access, owner-only platform management, and local computer-vision suggestions for Bennett University.",
    version="0.2.0",
    lifespan=lifespan,
)

allowed_frontend = os.getenv("FRONTEND_ORIGIN", "http://localhost:3000")
allowed_origins = {allowed_frontend}
if os.getenv("APP_ENV", "development").casefold() != "production":
    allowed_origins.update({"http://localhost:3000", "http://127.0.0.1:3000"})
app.add_middleware(
    CORSMiddleware,
    allow_origins=sorted(allowed_origins),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)

app.include_router(auth_router)
app.include_router(ai_router)
app.include_router(report_ai_router)
app.include_router(reports_router)
app.include_router(matches_router)
app.include_router(claims_router)
app.include_router(admin_router)
app.include_router(public_notifications_router)
app.include_router(staff_router)
app.include_router(notifications_router)
app.include_router(recognition_router)
app.include_router(analytics_router)
app.include_router(profile_router)
app.include_router(archive_router)
@app.get("/api/health", tags=["health"])
def health_check() -> dict[str, str]:
    """Return a small response when the backend is running."""
    return {"status": "ok", "service": "Retrieve API"}
