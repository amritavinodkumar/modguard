import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import get_settings
from .database import Base, engine
from . import models  # noqa: F401  (register tables)
from .routers import accounts, auth, comments, insights, oauth
from .services.analyzer import engine_status
from .services.cleanup import purge_offline_data

logging.basicConfig(level=logging.INFO)
settings = get_settings()
Base.metadata.create_all(bind=engine)
purge_offline_data()

app = FastAPI(title="MODGUARD API", version="0.1.0",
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


@app.get("/api/health")
def health():
    return {"status": "ok", "analysis_engine": engine_status(),
            "integrations": {"instagram": settings.instagram_configured, "youtube": settings.youtube_configured,
                             "n8n": bool(settings.n8n_webhook_url), "gemini": bool(settings.gemini_api_key)}}
