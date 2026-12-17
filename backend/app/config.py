"""Central configuration. All secrets come from environment variables / .env (never the frontend)."""
from functools import lru_cache
from pathlib import Path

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

    # AI
    gemini_api_key: str = ""
    gemini_model: str = "gemini-flash-latest"
    analysis_batch_size: int = 20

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
