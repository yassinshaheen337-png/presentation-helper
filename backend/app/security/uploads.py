from __future__ import annotations

import io
from dataclasses import dataclass

from PIL import Image, UnidentifiedImageError
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.core.config import get_settings
from app.core.errors import ValidationFailed

PDF_MAGIC = b"%PDF-"
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP", "TIFF", "BMP"}


@dataclass(slots=True)
class ValidatedPdf:
    data: bytes
    page_count: int


@dataclass(slots=True)
class ValidatedImage:
    data: bytes
    width: int
    height: int
    ext: str
    format: str


def read_limited(stream, limit: int) -> bytes:
    data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValidationFailed("file_too_large", "File exceeds the allowed size limit.")
    if not data:
        raise ValidationFailed("empty_file", "The uploaded file is empty.")
    return data


def validate_pdf(data: bytes) -> ValidatedPdf:
    """Content-based validation: magic bytes + a successful parse, not the filename."""
    settings = get_settings()
    if not data.startswith(PDF_MAGIC):
        raise ValidationFailed("not_a_pdf", "The file is not a valid PDF document.")
    if len(data) > settings.max_pdf_bytes:
        raise ValidationFailed("file_too_large", "The PDF exceeds the allowed size.")
    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception as exc:  # noqa: BLE001
                raise ValidationFailed(
                    "pdf_encrypted", "Password-protected PDFs are not supported."
                ) from exc
        page_count = len(reader.pages)
    except ValidationFailed:
        raise
    except (PdfReadError, Exception) as exc:  # noqa: BLE001
        raise ValidationFailed("pdf_unreadable", "The PDF could not be read.") from exc
    if page_count == 0:
        raise ValidationFailed("pdf_empty", "The PDF contains no pages.")
    if page_count > settings.max_upload_pages:
        raise ValidationFailed(
            "pdf_too_many_pages",
            f"The PDF has {page_count} pages; the limit is {settings.max_upload_pages}.",
        )
    return ValidatedPdf(data=data, page_count=page_count)


def validate_image(data: bytes) -> ValidatedImage:
    settings = get_settings()
    if len(data) > settings.max_image_bytes:
        raise ValidationFailed("file_too_large", "The image exceeds the allowed size.")
    try:
        with Image.open(io.BytesIO(data)) as img:
            img.verify()
        with Image.open(io.BytesIO(data)) as img:
            fmt = (img.format or "").upper()
            width, height = img.size
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ValidationFailed("not_an_image", "The file is not a supported image.") from exc
    if fmt not in ALLOWED_IMAGE_FORMATS:
        raise ValidationFailed("image_format", f"Image format {fmt or 'unknown'} is not allowed.")
    if width < 200 or height < 200:
        raise ValidationFailed("image_too_small", "Image is too small to be readable.")
    if width * height > settings.max_image_pixels:
        raise ValidationFailed("image_too_large", "Image resolution is too large.")
    ext = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp", "TIFF": "tif", "BMP": "bmp"}[fmt]
    return ValidatedImage(data=data, width=width, height=height, ext=ext, format=fmt)


MAX_FILENAME_LEN = 200


def safe_display_filename(name: str) -> str:
    """Keep a readable name for display only; never used to build a path."""
    name = (name or "").replace("\\", "/").split("/")[-1]
    cleaned = "".join(ch for ch in name if ch.isprintable() and ch not in '<>:"|?*')
    return cleaned[:MAX_FILENAME_LEN].strip() or "document.pdf"
