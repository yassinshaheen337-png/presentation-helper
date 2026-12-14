from __future__ import annotations

from fastapi import APIRouter

from app.core.config import get_settings
from app.integrations.ai.registry import ai_registry
from app.integrations.ocr.provider import get_ocr_provider
from app.schemas.admin import ConfigOut
from app.services.storage import get_storage

router = APIRouter(tags=["system"])


@router.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "academic-ai-workspace"}


@router.get("/config", response_model=ConfigOut)
def public_config() -> ConfigOut:
    settings = get_settings()
    provider = ai_registry().info()
    ocr = get_ocr_provider()
    return ConfigOut(
        ai_provider=provider["provider"],
        ai_available=bool(provider["available"]),
        ai_model=settings.ai_model,
        ocr_available=ocr.available,
        ocr_provider=ocr.name,
        google_oauth_enabled=settings.google_oauth_enabled,
        registration_enabled=settings.allow_registration,
        max_pdf_mb=settings.max_pdf_mb,
        max_image_mb=settings.max_image_mb,
        themes=["academic_classic", "modern_minimal", "scientific_visual"],
    )


@router.get("/health/storage")
def storage_health() -> dict:
    storage = get_storage()
    return {
        "root_writable": storage.root.exists(),
        "buckets": {
            name: sum(1 for _ in (storage.root / name).glob("*")) if (storage.root / name).exists() else 0
            for name in ("originals", "page_images", "assets", "exports")
        },
    }
