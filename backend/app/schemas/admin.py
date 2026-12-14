from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class AdminUserRow(BaseModel):
    id: str
    email: str
    display_name: str
    role: str
    is_active: bool
    book_count: int
    created_at: datetime
    last_login_at: datetime | None


class AdminJobRow(BaseModel):
    id: str
    job_type: str
    status: str
    stage: str
    progress: int
    attempts: int
    error_code: str
    error_message: str
    book_title: str
    created_at: datetime
    finished_at: datetime | None


class StorageStats(BaseModel):
    originals_bytes: int
    page_images_bytes: int
    assets_bytes: int
    exports_bytes: int
    book_count: int
    presentation_count: int


class AdminOverview(BaseModel):
    users: list[AdminUserRow]
    jobs: list[AdminJobRow]
    storage: StorageStats
    audit_events: list[dict]


class ConfigOut(BaseModel):
    ai_provider: str
    ai_available: bool
    ai_model: str
    ocr_available: bool
    ocr_provider: str
    google_oauth_enabled: bool
    registration_enabled: bool
    max_pdf_mb: int
    max_image_mb: int
    themes: list[str]
