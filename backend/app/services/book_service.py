from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import NotFound, ValidationFailed
from app.models import Book, BookPage
from app.security.uploads import (
    ValidatedImage,
    safe_display_filename,
    validate_image,
    validate_pdf,
)
from app.services import processing as processing_service
from app.services.storage import get_storage


@dataclass(slots=True)
class BookMetadata:
    title: str
    author: str = ""
    edition: str = ""
    subject: str = ""
    language: str = "auto"
    description: str = ""


def _clean(value: str, limit: int) -> str:
    return (value or "").strip()[:limit]


def create_pdf_book(
    db: Session,
    *,
    workspace_id: str,
    user_id: str,
    data: bytes,
    filename: str,
    metadata: BookMetadata,
) -> tuple[Book, str]:
    pdf = validate_pdf(data)
    storage = get_storage()
    rel, digest, size = storage.save_bytes("originals", pdf.data, "pdf")
    title = _clean(metadata.title, 400) or _clean(safe_display_filename(filename).rsplit(".", 1)[0], 400)
    if not title:
        raise ValidationFailed("missing_title", "A book title is required.")
    book = Book(
        workspace_id=workspace_id,
        created_by=user_id,
        title=title,
        author=_clean(metadata.author, 300),
        edition=_clean(metadata.edition, 120),
        subject=_clean(metadata.subject, 200),
        language=metadata.language if metadata.language in {"auto", "ar", "en", "mixed"} else "auto",
        description=_clean(metadata.description, 5000),
        source_kind="pdf",
        original_filename=safe_display_filename(filename),
        storage_path=rel,
        mime_type="application/pdf",
        size_bytes=size,
        sha256=digest,
        page_count=pdf.page_count,
        status="queued",
    )
    db.add(book)
    db.commit()
    db.refresh(book)
    job = processing_service.enqueue_book_processing(db, book)
    return book, job.id


def create_photo_book(
    db: Session,
    *,
    workspace_id: str,
    user_id: str,
    images: list[tuple[str, bytes]],
    metadata: BookMetadata,
) -> tuple[Book, str]:
    if not images:
        raise ValidationFailed("no_images", "Add at least one page photograph.")
    settings = get_settings()
    if len(images) > settings.max_upload_pages:
        raise ValidationFailed("too_many_images", "Too many photographs in one upload.")
    validated: list[ValidatedImage] = [validate_image(data) for _, data in images]
    storage = get_storage()
    title = _clean(metadata.title, 400) or "Scanned book"
    book = Book(
        workspace_id=workspace_id,
        created_by=user_id,
        title=title,
        author=_clean(metadata.author, 300),
        edition=_clean(metadata.edition, 120),
        subject=_clean(metadata.subject, 200),
        language=metadata.language if metadata.language in {"auto", "ar", "en", "mixed"} else "auto",
        description=_clean(metadata.description, 5000),
        source_kind="photos",
        original_filename=safe_display_filename(images[0][0]),
        mime_type="image/*",
        status="queued",
        page_count=len(validated),
    )
    db.add(book)
    db.flush()
    total_size = 0
    for index, (validated_image, (_original_name, _)) in enumerate(zip(validated, images, strict=True), start=1):
        rel, _, size = storage.save_bytes("page_images", validated_image.data, validated_image.ext)
        total_size += size
        db.add(
            BookPage(
                book_id=book.id,
                page_number=index,
                image_path=rel,
                width=validated_image.width,
                height=validated_image.height,
                extraction_method="ocr",
            )
        )
        if index == 1:
            book.cover_path = rel
    book.size_bytes = total_size
    db.commit()
    db.refresh(book)
    job = processing_service.enqueue_book_processing(db, book)
    return book, job.id


def add_photo_pages(
    db: Session, book: Book, images: list[tuple[str, bytes]]
) -> tuple[int, str | None]:
    if book.source_kind != "photos":
        raise ValidationFailed(
            "not_photo_book", "Pages can only be added to books created from photographs."
        )
    if not images:
        raise ValidationFailed("no_images", "Add at least one page photograph.")
    validated = [validate_image(data) for _, data in images]
    storage = get_storage()
    existing = db.query(BookPage).filter(BookPage.book_id == book.id).count()
    for offset, validated_image in enumerate(validated, start=1):
        rel, _, _ = storage.save_bytes("page_images", validated_image.data, validated_image.ext)
        db.add(
            BookPage(
                book_id=book.id,
                page_number=existing + offset,
                image_path=rel,
                width=validated_image.width,
                height=validated_image.height,
                extraction_method="ocr",
            )
        )
    book.page_count = existing + len(validated)
    book.status = "queued"
    db.commit()
    db.refresh(book)
    job = processing_service.enqueue_book_processing(db, book)
    return len(validated), job.id


def get_page_or_404(db: Session, book: Book, page_number: int) -> BookPage:
    page = (
        db.query(BookPage)
        .filter(BookPage.book_id == book.id, BookPage.page_number == page_number)
        .one_or_none()
    )
    if page is None:
        raise NotFound("page")
    return page


def image_bytes_for_page(db: Session, book: Book, page_number: int, dpi: int | None = None) -> bytes:
    from app.core.config import get_settings as _settings
    from app.integrations.documents.pdf import render_page_to_png

    page = get_page_or_404(db, book, page_number)
    storage = get_storage()
    if page.image_path and storage.exists(page.image_path) and dpi is None:
        return storage.absolute(page.image_path).read_bytes()
    if book.source_kind == "pdf" and book.storage_path:
        target_dpi = dpi or _settings().page_render_dpi
        png, _, _ = render_page_to_png(storage.absolute(book.storage_path), page_number, dpi=target_dpi)
        return png
    if page.image_path and storage.exists(page.image_path):
        return storage.absolute(page.image_path).read_bytes()
    raise NotFound("page image")


def read_image_for_correction(page: BookPage) -> bytes | None:
    storage = get_storage()
    if page.image_path and storage.exists(page.image_path):
        return storage.absolute(page.image_path).read_bytes()
    return None


def insert_manual_page_text(db: Session, page: BookPage, text: str) -> None:
    from app.integrations.documents.pdf import detect_language
    from app.integrations.documents.segmentation import segment_page_text
    from app.integrations.documents.text_processing import search_normalize

    # Preserve the original machine-extracted text before a human overwrites the
    # editable text. The original is never discarded silently.
    if not page.raw_text_original and page.raw_text:
        page.raw_text_original = page.raw_text
    page.raw_text = text
    page.char_count = len(text.strip())
    page.language = detect_language(text) if text.strip() else "unknown"
    page.extraction_method = "manual"
    page.confidence = 1.0
    page.needs_review = False
    page.review_reason = ""
    page.ocr_candidate = False
    page.ocr_state = "reviewed"
    db.commit()
    book = db.get(Book, page.book_id)
    if book is None:
        return
    blocks = segment_page_text(text, page_number=page.page_number, extraction_method="text", base_confidence=1.0)
    chapters = [
        {
            "id": chapter.id,
            "title": chapter.title,
            "start_page": chapter.start_page,
            "end_page": chapter.end_page,
            "lessons": [
                {
                    "id": lesson.id,
                    "start_page": lesson.start_page,
                    "end_page": lesson.end_page,
                }
                for lesson in chapter.lessons
            ],
        }
        for chapter in book.chapters
    ]
    from app.models import ContentBlock
    from app.services.processing import PageResult

    # Replace only this page's blocks; other pages stay untouched.
    db.query(ContentBlock).filter(ContentBlock.page_id == page.id).delete()
    db.flush()
    result = PageResult(
        page_number=page.page_number,
        text=text,
        language=page.language,
        method="manual",
        confidence=1.0,
        needs_review=False,
        review_reason="",
        image_path=page.image_path,
        thumbnail_path=page.thumbnail_path,
        width=page.width,
        height=page.height,
        blocks=blocks,
    )
    from app.services.processing import PIPELINE_VERSION

    chapter_id = None
    lesson_id = None
    for chapter in chapters:
        if chapter["start_page"] <= page.page_number <= chapter["end_page"]:
            chapter_id = chapter["id"]
            for lesson in chapter["lessons"]:
                if lesson["start_page"] <= page.page_number <= lesson["end_page"]:
                    lesson_id = lesson["id"]
            break
    import json as _json

    for block in result.blocks:
        db.add(
            ContentBlock(
                workspace_id=book.workspace_id,
                book_id=book.id,
                page_id=page.id,
                chapter_id=chapter_id,
                lesson_id=lesson_id,
                page_number=page.page_number,
                block_type=block.block_type,
                text=block.text,
                search_text=search_normalize(block.text),
                data=_json.dumps(block.data, ensure_ascii=False),
                language=block.language,
                confidence=block.confidence,
                bbox=block.bbox,
                order_index=block.order_index,
                needs_review=False,
                pipeline_version=PIPELINE_VERSION,
            )
        )
    db.commit()
