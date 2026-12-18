"""Central configuration. All secrets come from environment variables / .env (never the frontend)."""
from functools import lru_cache
from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    secret_key: str = "dev-insecure-change-me-set-SECRET_KEY-in-backend-env"
    token_encryption_key: str = ""  # optional Fernet key; derived from secret_key when empty
    access_token_minutes: int = 60 * 12
    database_url: str = f"sqlite:///{BASE_DIR / 'modguard.db'}"
    frontend_url: str = "http://localhost:5173"
    backend_url: str = "http://localhost:8000"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    max_upload_mb: int = 10

    # Public deployment: the one HTTPS address where MODGUARD is served (e.g. https://modguard.example.com).
    # When set, the frontend URL, CORS origin and both OAuth redirect URIs default to it.
    public_url: str = ""
    # Shown on the Privacy, Terms and Data deletion pages so users know who to contact.
    contact_email: str = ""
    operator_name: str = "the MODGUARD team"

    # Email for password-reset links (any SMTP provider, e.g. Gmail: smtp.gmail.com, 587, an app password)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""  # e.g. "MODGUARD <you@gmail.com>"

    # AI
    gemini_api_key: str = ""
    gemini_model: str = "gemini-flash-latest"
    analysis_batch_size: int = 20
    gemini_requests_per_minute: int = 8  # stay under the free tier's per-minute limit (raise on a paid plan)

    # n8n
    n8n_webhook_url: str = ""
    n8n_webhook_secret: str = ""
    n8n_timeout_seconds: int = 60

    # Server-side auto-sync: fetch + analyse new comments for every connected account every N minutes,
    # even when nobody has MODGUARD open. 0 turns it off. YouTube quota: ~8 units per channel per run.
    auto_sync_minutes: int = 10

    # Instagram API with Unified Login (Meta / Facebook Login for Business)
    meta_app_id: str = ""            # the Meta app ID (NOT the "Instagram app ID")
    meta_app_secret: str = ""        # the Meta app secret (App settings > Basic)
    instagram_config_id: str = ""    # config_id of the configuration in "API setup with Unified login"
    instagram_redirect_uri: str = "https://YOUR-NGROK-DOMAIN/api/oauth/instagram/callback"  # Meta requires HTTPS
    meta_graph_version: str = "v27.0"

    # Google OAuth / YouTube Data API v3
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/oauth/youtube/callback"

    @model_validator(mode="after")
    def _public_defaults(self):
        url = self.public_url.strip().rstrip("/")
        if url:
            self.public_url = url
            if self.frontend_url == "http://localhost:5173":
                self.frontend_url = url
            if url not in self.cors_origins:
                self.cors_origins = f"{self.cors_origins},{url}"
            if self.google_redirect_uri.startswith("http://localhost"):
                self.google_redirect_uri = f"{url}/api/oauth/youtube/callback"
            if "YOUR-" in self.instagram_redirect_uri:
                self.instagram_redirect_uri = f"{url}/api/oauth/instagram/callback"
        # Hosts such as Render, Railway and Neon hand out postgres:// URLs; SQLAlchemy needs the driver named.
        for prefix in ("postgres://", "postgresql://"):
            if self.database_url.startswith(prefix):
                self.database_url = "postgresql+psycopg://" + self.database_url[len(prefix):]
        if not self.is_dev and (self.secret_key.startswith("dev-insecure") or len(self.secret_key) < 32):
            raise ValueError("APP_ENV is production but SECRET_KEY is missing or too short (use 32+ random characters).")
        return self

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_dev(self) -> bool:
        return self.app_env.lower() in {"development", "dev", "local"}

    @property
    def instagram_configured(self) -> bool:
        return bool(self.meta_app_id and self.meta_app_secret and self.instagram_config_id
                    and self.instagram_redirect_uri.startswith("https://") and "YOUR-" not in self.instagram_redirect_uri)

    @property
    def youtube_configured(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret)


@lru_cache
def get_settings() -> Settings:
    return Settings()
