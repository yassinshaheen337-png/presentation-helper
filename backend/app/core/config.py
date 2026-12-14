from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Runtime configuration. All secrets come from environment / .env only."""

    model_config = SettingsConfigDict(
        env_file=(PROJECT_DIR / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Academic AI Workspace"
    environment: str = "development"
    debug: bool = False

    # Public origin of the frontend, used for CORS and Origin (CSRF) checks.
    frontend_origin: str = "http://localhost:5173"
    api_prefix: str = "/api/v1"

    database_url: str = f"sqlite:///{(BACKEND_DIR / 'app.db').as_posix()}"

    storage_root: Path = PROJECT_DIR / "storage"

    session_cookie_name: str = "aaiw_session"
    session_ttl_hours: int = 24 * 14
    secure_cookies: bool = False

    max_pdf_mb: int = 200
    max_image_mb: int = 25
    max_image_pixels: int = 40_000_000
    max_upload_pages: int = 1200

    # Background processing
    page_render_dpi: int = 140
    # OCR needs higher-resolution input than the reading view. 300 DPI is the
    # recommended working range (200–300) for Tesseract on scanned pages.
    ocr_render_dpi: int = 300
    job_poll_seconds: float = 1.5
    job_max_attempts: int = 3
    pipeline_version: str = "pipeline-1.0"

    # OCR: "auto" uses Tesseract if found on PATH, "tesseract", or "none".
    ocr_provider: str = "auto"
    tesseract_cmd: str = "tesseract"
    tesseract_languages: str = "ara+eng"
    # Optional explicit tessdata directory (needed when language files live
    # outside the installed Tesseract directory, e.g. a per-user install).
    tesseract_tessdata: str = ""

    # AI: none | ollama | openai_compatible
    ai_provider: str = "none"
    ai_base_url: str = "http://127.0.0.1:11434"
    ai_model: str = ""
    ai_api_key: str = ""
    ai_timeout_seconds: float = 120.0

    # Google OAuth (optional)
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/v1/auth/google/callback"

    allow_registration: bool = True
    admin_email: str = ""

    log_level: str = "INFO"

    @property
    def max_pdf_bytes(self) -> int:
        return self.max_pdf_mb * 1024 * 1024

    @property
    def max_image_bytes(self) -> int:
        return self.max_image_mb * 1024 * 1024

    @property
    def google_oauth_enabled(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret)

    def bucket(self, name: str) -> Path:
        path = self.storage_root / name
        path.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache
def get_settings() -> Settings:
    return Settings()
