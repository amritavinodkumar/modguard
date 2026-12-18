import logging
from pathlib import Path
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import get_settings
from .database import Base, engine, ensure_schema
from . import models  # noqa: F401  (register tables)
from .routers import accounts, auth, comments, insights, oauth
from .services.analyzer import engine_status
from .services.cleanup import purge_offline_data

logging.basicConfig(level=logging.INFO)
settings = get_settings()
Base.metadata.create_all(bind=engine)
ensure_schema()
purge_offline_data()

log = logging.getLogger("modguard.autosync")


def run_auto_sync_once() -> int:
    """One pass of the background job over every user with a connected account. Returns new comments analysed."""
    from sqlalchemy import select

    from .database import SessionLocal
    from .routers.accounts import sync_user
    from .services.core import retry_with_ai
    total = 0
    with SessionLocal() as db:
        for uid in db.scalars(select(models.ConnectedAccount.user_id).distinct()).all():
            user = db.get(models.User, uid)
            if not user:
                continue
            try:
                r = sync_user(db, user, background=True)
                total += r.get("new", 0)
                if r.get("new"):
                    log.info("auto-sync user %s: %s new comment(s) analysed", uid, r["new"])
            except Exception:  # noqa: BLE001
                db.rollback()
                log.exception("auto-sync failed for user %s", uid)
            try:  # comments that earlier fell back to the rules get another AI attempt
                fixed = retry_with_ai(db, user)
                if fixed:
                    log.info("auto-refresh user %s: %s comment(s) re-analysed", uid, fixed)
            except Exception:  # noqa: BLE001
                db.rollback()
                log.exception("AI retry failed for user %s", uid)
    return total


def _auto_sync_loop(stop: threading.Event, minutes: int) -> None:
    """Background job: keeps every connected account synced and analysed while the server runs."""
    if stop.wait(60):  # let the server finish starting first
        return
    while not stop.is_set():
        run_auto_sync_once()
        if stop.wait(minutes * 60):
            return


@asynccontextmanager
async def lifespan(_: FastAPI):
    stop = threading.Event()
    if settings.auto_sync_minutes > 0:
        threading.Thread(target=_auto_sync_loop, args=(stop, settings.auto_sync_minutes), daemon=True,
                         name="modguard-auto-sync").start()
        log.info("Auto-sync on: every %s minutes", settings.auto_sync_minutes)
    yield
    stop.set()


app = FastAPI(title="MODGUARD API", version="0.1.0", lifespan=lifespan,
              description="AI-powered social media community protection and intelligence platform")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_list, allow_credentials=True,
                   allow_methods=["GET", "POST", "PUT", "DELETE"], allow_headers=["Authorization", "Content-Type"])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return resp


@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError):
    errs = []
    for e in exc.errors():
        field = ".".join(str(x) for x in e.get("loc", [])[1:]) or "request"
        errs.append(f"{field}: {e.get('msg', 'invalid').replace('Value error, ', '')}")
    return JSONResponse(status_code=422, content={"detail": "; ".join(errs), "errors": errs})


for r in (auth.router, oauth.router, accounts.router, comments.router, insights.router):
    app.include_router(r)


@app.get("/api/public")
def public_info():
    """Non-secret details for the public Privacy / Terms / Data deletion pages."""
    return {"operator": settings.operator_name, "contact_email": settings.contact_email,
            "public_url": settings.public_url or settings.frontend_url}


@app.get("/api/health")
def health():
    return {"status": "ok", "analysis_engine": engine_status(), "setup_hints": settings.is_dev,
            "integrations": {"instagram": settings.instagram_configured, "youtube": settings.youtube_configured,
                             "n8n": bool(settings.n8n_webhook_url), "gemini": bool(settings.gemini_api_key)}}


# ---------------------------------------------------------------- serve the built website (production)
# After `npm run build`, one server delivers both the website and the API from the same address,
# which is what a public deployment (and Meta / Google review) needs.
FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if (FRONTEND_DIST / "index.html").exists():
    from fastapi.responses import FileResponse

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse(status_code=404, content={"detail": "Not found"})
        f = (FRONTEND_DIST / full_path).resolve()
        if full_path and f.is_file() and FRONTEND_DIST in f.parents:
            return FileResponse(f)
        return FileResponse(FRONTEND_DIST / "index.html")  # client-side routes like /dashboard
