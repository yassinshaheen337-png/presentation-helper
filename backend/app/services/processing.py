from __future__ import annotations

import json
from dataclasses import dataclass

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import utcnow
from app.integrations.documents.layout import (
    LineBox,
    Span,
    build_layout,
    layout_to_json,
    lines_from_words,
)
from app.integrations.documents.pdf import (
    detect_language,
    extract_page_texts,
    pdf_page_count,
    render_and_store,
    render_page_to_png,
)
from app.integrations.documents.segmentation import (
    BlockDraft,
    blocks_from_layout,
    detect_structure,
    segment_page_text,
)
from app.integrations.documents.text_processing import (
    count_column_merge_lines,
    extraction_quality,
    ocr_candidate_decision,
    search_normalize,
)
from app.integrations.ocr.provider import get_ocr_provider
from app.models import Book, BookPage, Chapter, ContentBlock, Job, Lesson, PageLayout
from app.services.storage import LocalStorage, get_storage

PIPELINE_VERSION = "pipeline-1.2"


class ProcessingError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(slots=True)
class PageResult:
    page_number: int
    text: str
    language: str
    method: str
    confidence: float
    needs_review: bool
    review_reason: str
    image_path: str
    thumbnail_path: str
    width: int
    height: int
    blocks: list[BlockDraft]
    original_text: str = ""
    ocr_candidate: bool = False
    ocr_candidate_reason: str = ""
    ocr_text: str = ""
    ocr_state: str = ""
    # Spatial layout snapshots kept for review tooling. ``layout`` is the layout
    # the content blocks were built from; ``ocr_layout`` is the OCR-derived
    # layout when OCR ran, kept side by side with the PDF text layer so a human
    # can compare both orderings without either one overwriting the other.
    layout: dict | None = None
    layout_source: str = ""
    ocr_layout: dict | None = None
    page_width: float = 0.0
    page_height: float = 0.0


def _progress(db: Session, job: Job, *, stage: str, progress: int, detail: str = "") -> None:
    job.stage = stage
    job.progress = max(0, min(100, progress))
    job.heartbeat_at = utcnow()
    if detail:
        book = db.get(Book, job.book_id) if job.book_id else None
        if book is not None:
            book.status_detail = detail[:400]
    db.commit()


def _set_book_status(db: Session, book: Book, status: str, detail: str = "") -> None:
    book.status = status
    book.status_detail = detail[:400]
    book.pipeline_version = PIPELINE_VERSION
    db.commit()


def _ocr_page(
    db: Session,
    storage: LocalStorage,
    page: BookPage,
    *,
    image_bytes: bytes | None = None,
) -> tuple[str, float, str, bool, str, list]:
    provider = get_ocr_provider()
    if not provider.available:
        return (
            "",
            0.0,
            "unavailable",
            True,
            "No OCR engine is installed; this page needs manual review or text entry.",
            [],
        )
    if image_bytes is None:
        try:
            image_bytes = storage.absolute(page.image_path).read_bytes()
        except Exception:  # noqa: BLE001
            return ("", 0.0, "ocr", True, "Page image is missing; cannot run OCR.", [])
    result = provider.recognize(image_bytes)
    if not result.text.strip():
        return (
            "",
            result.confidence,
            "ocr",
            True,
            "OCR produced no text; page needs review.",
            list(result.words),
        )
    confidence = round(result.confidence / 100.0, 3) if result.confidence > 1 else round(result.confidence, 3)
    needs_review = confidence < 0.7
    reason = (
        f"OCR confidence {result.confidence:.0f}% is below the review threshold."
        if needs_review
        else ""
    )
    page.ocr_confidence = result.confidence
    # Word boxes are returned so the caller can rebuild the page layout; the OCR
    # string itself is stored unchanged and never promoted to evidence.
    return (result.text, confidence, "ocr", needs_review, reason, list(result.words))


def _ocr_layout(
    words: list,
    page: BookPage,
    confidence: float,
    *,
    ocr_size: tuple[int, int] | None = None,
) -> tuple[dict | None, list | None]:
    """Build a layout snapshot from Tesseract word boxes (OCR stays unverified).

    Tesseract reports boxes in the pixel space of the image it was given, which
    is rendered at ``ocr_render_dpi`` while the stored page image and therefore
    ``page.width``/``page.height`` use ``page_render_dpi``. Word boxes are scaled
    into page space before any band/heading logic runs, otherwise every OCR line
    looks oversized and every page edge looks like a header or footer band.
    """
    if not words:
        return None, None
    lines = lines_from_words(words)
    if not lines:
        return None, None
    width = float(getattr(page, "width", 0) or 0)
    height = float(getattr(page, "height", 0) or 0)
    if width <= 0:
        width = max(line.right for line in lines)
    if height <= 0:
        height = max(line.bottom for line in lines)
    if ocr_size and ocr_size[0] > 0 and width > 0:
        scale = width / float(ocr_size[0])
        # Only rescale for a genuine resolution difference; identical spaces stay
        # untouched so OCR-only books keep their original coordinates.
        if abs(scale - 1.0) > 0.01:
            lines = [
                LineBox(
                    text=line.text,
                    x=line.x * scale,
                    y=line.y * scale,
                    width=line.width * scale,
                    height=line.height * scale,
                    font_size=line.font_size * scale,
                    direction=line.direction,
                    spans=[
                        Span(
                            text=span.text,
                            x=span.x * scale,
                            y=span.y * scale,
                            width=span.width * scale,
                            height=span.height * scale,
                            font_size=span.font_size * scale,
                            confidence=span.confidence,
                        )
                        for span in line.spans
                    ],
                    confidence=line.confidence,
                )
                for line in lines
            ]
    blocks = build_layout(
        lines,
        page_width=width,
        page_height=height,
        source="ocr",
        base_confidence=confidence,
    )
    return layout_to_json(blocks), blocks


def process_book(db: Session, job: Job) -> dict:
    settings = get_settings()
    storage = get_storage()
    book = db.get(Book, job.book_id) if job.book_id else None
    if book is None:
        raise ProcessingError("book_missing", "The book for this job no longer exists.")

    _set_book_status(db, book, "processing", "Processing started")
    _progress(db, job, stage="validating", progress=2, detail="Validating source file")

    page_results: list[PageResult] = []
    ocr_used = False
    ocr_missing_pages: list[int] = []

    if book.source_kind == "pdf":
        if not book.storage_path:
            raise ProcessingError("source_missing", "The stored PDF is missing.")
        path = storage.absolute(book.storage_path)
        page_count = pdf_page_count(path)
        book.page_count = page_count
        db.commit()
        _progress(db, job, stage="rendering", progress=8, detail=f"Rendering {page_count} pages")

        existing = {p.page_number: p for p in db.execute(
            select(BookPage).where(BookPage.book_id == book.id)
        ).scalars()}
        _progress(db, job, stage="extracting_text", progress=10, detail="Extracting text layer")
        texts = extract_page_texts(path, max_pages=page_count)
        text_by_page = {t.page_number: t for t in texts}

        for index in range(1, page_count + 1):
            entry = text_by_page.get(index)
            text_layer = entry.text if entry else ""
            original_text = entry.raw_text if entry and entry.raw_text else text_layer
            chunks = entry.chunks if entry else []
            image_count = entry.image_count if entry else 0
            layout_merges = entry.column_merge_lines if entry else 0
            page = existing.get(index)
            if page is None:
                page = BookPage(book_id=book.id, page_number=index)
                db.add(page)
                db.flush()
            if not page.image_path:
                try:
                    rel, thumb, width, height = render_and_store(
                        storage, "page_images", path, index, settings.page_render_dpi
                    )
                except Exception as exc:  # noqa: BLE001
                    raise ProcessingError(
                        "render_failed", f"Could not render page {index}: {exc}"
                    ) from exc
                page.image_path = rel
                page.thumbnail_path = thumb
                page.width = width
                page.height = height

            page.ocr_confidence = None
            source_text = text_layer or original_text
            needs_review = False
            reason = ""
            quality = extraction_quality(source_text, column_merge_lines=layout_merges)
            if not source_text.strip():
                needs_review = True
                reason = "No machine-readable text layer; OCR or manual entry is required."
            elif quality.is_corrupt:
                needs_review = True
                reason = "Extraction quality: " + "; ".join(quality.reasons)

            # Routing is based on quality and source-layout signals, never on the
            # character count alone. Every page already flagged for review is a
            # candidate regardless of how much text it happens to contain.
            merge_lines = max(layout_merges, count_column_merge_lines(source_text))
            candidate = ocr_candidate_decision(
                source_text,
                quality=quality,
                needs_review=needs_review,
                column_merge_lines=merge_lines,
            )
            if candidate.candidate:
                needs_review = True
                if candidate.reason_text:
                    reason = (
                        f"{reason} OCR candidate: {candidate.reason_text}".strip()
                        if reason
                        else f"OCR candidate: {candidate.reason_text}"
                    )

            ocr_text = ""
            ocr_state = "not_candidate"
            ocr_layout: dict | None = None
            if candidate.candidate:
                # OCR receives a separately rendered, higher-DPI image. The stored
                # reading image (140 DPI) is not silently reused as OCR input. Skip
                # the expensive render entirely when no engine is installed.
                ocr_image: bytes | None = None
                ocr_size: tuple[int, int] | None = None
                if get_ocr_provider().available:
                    try:
                        ocr_image, ocr_w, ocr_h = render_page_to_png(
                            path, index, dpi=settings.ocr_render_dpi
                        )
                        ocr_size = (ocr_w, ocr_h)
                    except Exception:  # noqa: BLE001 - OCR can fall back to the stored image
                        ocr_image = None
                        ocr_size = None
                (
                    ocr_text,
                    _ocr_conf,
                    ocr_method,
                    ocr_review,
                    ocr_reason,
                    ocr_words,
                ) = _ocr_page(db, storage, page, image_bytes=ocr_image)
                if ocr_text:
                    ocr_state = "ocr_completed"
                    ocr_used = True
                    # OCR layout is stored beside the text layout for comparison.
                    # It never replaces the page text and never becomes evidence.
                    ocr_layout, _ocr_blocks = _ocr_layout(
                        ocr_words, page, _ocr_conf, ocr_size=ocr_size
                    )
                    if ocr_review:
                        needs_review = True
                        reason = f"{reason} {ocr_reason}".strip()
                else:
                    ocr_state = "unavailable" if ocr_method == "unavailable" else "failed"
                    needs_review = True
                    if ocr_reason:
                        reason = f"{reason} {ocr_reason}".strip()
                    ocr_missing_pages.append(index)

            # A text layer keeps a fixed baseline reduced only by measured damage.
            # The mere presence of text never raises confidence, and OCR output is
            # stored separately rather than promoted to evidence quality.
            confidence = round(
                max(0.05, min(0.95, 0.95 * (1.0 - quality.confidence_penalty))), 3
            )
            method = "text" if source_text.strip() else "none"
            if not source_text.strip():
                confidence = 0.1

            page.raw_text = source_text
            page.raw_text_original = original_text
            page.char_count = len(source_text.strip())
            page.language = detect_language(source_text) if source_text.strip() else "unknown"
            page.extraction_method = method
            page.confidence = confidence
            page.needs_review = needs_review
            page.review_reason = reason[:300]
            page.ocr_candidate = candidate.candidate
            page.ocr_candidate_reason = candidate.reason_text[:500]
            page.ocr_text = ocr_text or None
            page.ocr_state = ocr_state
            page.pipeline_version = PIPELINE_VERSION

            # Layout analysis runs on positioned lines before any text is
            # flattened. The legacy text-only segmenter is only a fallback for
            # pages that produced no positioned lines at all.
            layout_snapshot: dict | None = None
            layout_blocks = None
            if entry is not None and entry.lines:
                layout_blocks = build_layout(
                    entry.lines,
                    page_width=entry.reading_width or entry.width,
                    page_height=entry.reading_height or entry.height,
                    image_count=image_count,
                    source="text",
                    base_confidence=confidence,
                )
            if layout_blocks:
                layout_snapshot = layout_to_json(layout_blocks)
                blocks = blocks_from_layout(
                    layout_blocks,
                    page_number=index,
                    extraction_method="text",
                    base_confidence=confidence,
                )
            else:
                blocks = segment_page_text(
                    source_text,
                    page_number=index,
                    chunks=chunks,
                    image_count=image_count,
                    extraction_method="text",
                    base_confidence=confidence,
                )
            page_results.append(
                PageResult(
                    page_number=index,
                    text=source_text,
                    language=page.language,
                    method=method,
                    confidence=confidence,
                    needs_review=needs_review,
                    review_reason=reason,
                    image_path=page.image_path,
                    thumbnail_path=page.thumbnail_path,
                    width=page.width,
                    height=page.height,
                    blocks=blocks,
                    original_text=original_text,
                    ocr_candidate=candidate.candidate,
                    ocr_candidate_reason=candidate.reason_text,
                    ocr_text=ocr_text,
                    ocr_state=ocr_state,
                    layout=layout_snapshot,
                    layout_source="text" if layout_snapshot else "",
                    ocr_layout=ocr_layout,
                    page_width=(entry.reading_width or entry.width) if entry else 0.0,
                    page_height=(entry.reading_height or entry.height) if entry else 0.0,
                )
            )
            if index % 10 == 0 or index == page_count:
                pct = 10 + int(60 * index / max(page_count, 1))
                _progress(
                    db, job, stage="rendering", progress=pct, detail=f"Processed page {index}/{page_count}"
                )
            else:
                db.commit()
    elif book.source_kind == "photos":
        pages = list(
            db.execute(
                select(BookPage).where(BookPage.book_id == book.id).order_by(BookPage.page_number)
            ).scalars()
        )
        book.page_count = len(pages)
        db.commit()
        for idx, page in enumerate(pages, start=1):
            (
                ocr_text,
                ocr_conf,
                method,
                _needs_review,
                reason,
                ocr_words,
            ) = _ocr_page(db, storage, page)
            if ocr_text:
                ocr_used = True
                ocr_state = "ocr_completed"
            else:
                ocr_missing_pages.append(page.page_number)
                ocr_state = "unavailable" if method == "unavailable" else "failed"
                reason = reason or "Page photograph could not be read by OCR."
            # A photograph has no PDF text layer. OCR output is the only text, is
            # stored separately as well, and stays unverified until a human reviews it.
            needs_review = True
            page.raw_text = ocr_text
            page.raw_text_original = ""
            page.char_count = len(ocr_text.strip())
            page.language = detect_language(ocr_text) if ocr_text.strip() else "unknown"
            page.extraction_method = "ocr" if ocr_text else "none"
            page.confidence = max(min(ocr_conf, 0.95), 0.05) if ocr_text else 0.1
            page.needs_review = needs_review
            page.review_reason = (reason or "OCR output must be reviewed before use.")[:300]
            page.ocr_candidate = True
            page.ocr_candidate_reason = "Page photograph has no machine-readable text layer"
            page.ocr_text = ocr_text or None
            page.ocr_state = ocr_state
            page.pipeline_version = PIPELINE_VERSION
            ocr_layout, ocr_blocks = _ocr_layout(ocr_words, page, page.confidence)
            if ocr_blocks:
                blocks = blocks_from_layout(
                    ocr_blocks,
                    page_number=page.page_number,
                    extraction_method="ocr",
                    base_confidence=page.confidence,
                )
            else:
                blocks = segment_page_text(
                    ocr_text,
                    page_number=page.page_number,
                    image_count=0,
                    extraction_method="ocr",
                    base_confidence=page.confidence,
                )
            page_results.append(
                PageResult(
                    page_number=page.page_number,
                    text=ocr_text,
                    language=page.language,
                    method=page.extraction_method,
                    confidence=page.confidence,
                    needs_review=needs_review,
                    review_reason=reason,
                    image_path=page.image_path,
                    thumbnail_path=page.thumbnail_path,
                    width=page.width,
                    height=page.height,
                    blocks=blocks,
                    original_text="",
                    ocr_candidate=True,
                    ocr_candidate_reason=page.ocr_candidate_reason,
                    ocr_text=ocr_text,
                    ocr_state=ocr_state,
                    layout=ocr_layout,
                    layout_source="ocr" if ocr_layout else "",
                    page_width=float(page.width or 0),
                    page_height=float(page.height or 0),
                )
            )
            _progress(
                db,
                job,
                stage="ocr",
                progress=10 + int(60 * idx / max(len(pages), 1)),
                detail=f"OCR page {idx}/{len(pages)}",
            )
    else:
        raise ProcessingError("unsupported_source", "This book type cannot be processed.")

    _progress(db, job, stage="structuring", progress=75, detail="Detecting chapters and lessons")
    chapters = _rebuild_structure(db, book, page_results)
    _progress(db, job, stage="blocks", progress=85, detail="Saving structured content")
    _rebuild_blocks(db, book, page_results, chapters)
    _rebuild_layouts(db, book, page_results)

    review_pages = [p.page_number for p in page_results if p.needs_review]
    ocr_candidate_pages = [p.page_number for p in page_results if p.ocr_candidate]
    book.page_count = len(page_results)
    first_page = next((p for p in page_results if p.thumbnail_path), None) or next(
        (p for p in page_results if p.image_path), None
    )
    if first_page:
        book.cover_path = first_page.thumbnail_path or first_page.image_path

    if review_pages:
        _set_book_status(
            db,
            book,
            "needs_review",
            f"{len(review_pages)} page(s) need review: {_page_list(review_pages)}",
        )
        job.status = "needs_review"
    else:
        _set_book_status(db, book, "ready", "Processing complete")
        job.status = "completed"

    result = {
        "pages": len(page_results),
        "chapters": len(chapters),
        "lessons": sum(len(c["lessons"]) for c in chapters),
        "review_pages": review_pages,
        "ocr_candidate_pages": ocr_candidate_pages,
        "ocr_used": ocr_used,
        "ocr_unavailable_pages": ocr_missing_pages,
        "pipeline_version": PIPELINE_VERSION,
    }
    job.result = json.dumps(result, ensure_ascii=False)
    job.progress = 100
    job.stage = "completed" if job.status == "completed" else "needs_review"
    job.finished_at = utcnow()
    job.heartbeat_at = utcnow()
    db.commit()
    return result


def _page_list(pages: list[int], limit: int = 12) -> str:
    shown = ", ".join(str(p) for p in pages[:limit])
    if len(pages) > limit:
        shown += f" (+{len(pages) - limit} more)"
    return shown


def _rebuild_structure(db: Session, book: Book, pages: list[PageResult]) -> list[dict]:
    for chapter in db.execute(select(Chapter).where(Chapter.book_id == book.id)).scalars().all():
        db.delete(chapter)
    db.flush()

    page_texts = [(p.page_number, p.text) for p in pages]
    raw_chapters = detect_structure(page_texts)
    created: list[dict] = []
    for order, raw in enumerate(raw_chapters):
        chapter = Chapter(
            book_id=book.id,
            title=raw["title"][:400],
            order_index=order,
            start_page=max(1, raw["start_page"]),
            end_page=max(raw["start_page"], raw["end_page"]),
        )
        db.add(chapter)
        db.flush()
        lessons: list[dict] = []
        for lesson_order, raw_lesson in enumerate(raw.get("lessons", [])):
            lesson = Lesson(
                book_id=book.id,
                chapter_id=chapter.id,
                title=raw_lesson["title"][:400],
                order_index=lesson_order,
                start_page=max(1, raw_lesson["start_page"]),
                end_page=max(raw_lesson["start_page"], raw_lesson["end_page"]),
            )
            db.add(lesson)
            db.flush()
            lessons.append(
                {
                    "id": lesson.id,
                    "start_page": lesson.start_page,
                    "end_page": lesson.end_page,
                }
            )
        # A chapter without sub-headings still becomes one directly selectable lesson.
        if not lessons:
            lesson = Lesson(
                book_id=book.id,
                chapter_id=chapter.id,
                title=chapter.title[:400],
                order_index=0,
                start_page=chapter.start_page,
                end_page=chapter.end_page,
            )
            db.add(lesson)
            db.flush()
            lessons.append(
                {
                    "id": lesson.id,
                    "start_page": lesson.start_page,
                    "end_page": lesson.end_page,
                }
            )
        created.append(
            {
                "id": chapter.id,
                "title": chapter.title,
                "start_page": chapter.start_page,
                "end_page": chapter.end_page,
                "lessons": lessons,
            }
        )
    db.commit()
    return created


def _rebuild_blocks(
    db: Session, book: Book, pages: list[PageResult], chapters: list[dict]
) -> None:
    db.execute(delete(ContentBlock).where(ContentBlock.book_id == book.id))
    db.flush()
    page_ids = {
        p.page_number: p.id
        for p in db.execute(select(BookPage).where(BookPage.book_id == book.id)).scalars()
    }

    def locate(page_number: int) -> tuple[str | None, str | None]:
        for chapter in chapters:
            if chapter["start_page"] <= page_number <= chapter["end_page"]:
                for lesson in chapter["lessons"]:
                    if lesson["start_page"] <= page_number <= lesson["end_page"]:
                        return chapter["id"], lesson["id"]
                return chapter["id"], None
        return None, None

    for page in pages:
        page_id = page_ids.get(page.page_number)
        if page_id is None:
            continue
        chapter_id, lesson_id = locate(page.page_number)
        for block in page.blocks:
            db.add(
                ContentBlock(
                    workspace_id=book.workspace_id,
                    book_id=book.id,
                    page_id=page_id,
                    chapter_id=chapter_id,
                    lesson_id=lesson_id,
                    page_number=page.page_number,
                    block_type=block.block_type,
                    text=block.text,
                    search_text=search_normalize(block.text),
                    data=json.dumps(block.data, ensure_ascii=False),
                    language=block.language,
                    confidence=block.confidence,
                    bbox=block.bbox,
                    order_index=block.order_index,
                    needs_review=block.needs_review or page.needs_review,
                    pipeline_version=PIPELINE_VERSION,
                )
            )
    db.commit()


def _rebuild_layouts(db: Session, book: Book, pages: list[PageResult]) -> None:
    """Persist one layout snapshot per page and text source.

    Layouts are diagnostic records used by review tooling. They never feed the
    evidence path: ``raw_text``, ``ocr_text``, review flags, and verification all
    stay exactly as before this feature existed.
    """
    db.execute(delete(PageLayout).where(PageLayout.book_id == book.id))
    db.flush()
    page_ids = {
        p.page_number: p.id
        for p in db.execute(select(BookPage).where(BookPage.book_id == book.id)).scalars()
    }
    for page in pages:
        page_id = page_ids.get(page.page_number)
        if page_id is None:
            continue
        snapshots: list[tuple[str, dict]] = []
        if page.layout and page.layout_source == "text":
            snapshots.append(("text", page.layout))
        elif page.layout and page.layout_source == "ocr":
            snapshots.append(("ocr", page.layout))
        if page.ocr_layout:
            snapshots.append(("ocr", page.ocr_layout))
        for source, snapshot in snapshots:
            blocks = snapshot.get("blocks") or []
            db.add(
                PageLayout(
                    workspace_id=book.workspace_id,
                    book_id=book.id,
                    page_id=page_id,
                    page_number=page.page_number,
                    source=source,
                    engine="pypdf" if source == "text" else "tesseract",
                    layout_version=str(snapshot.get("version", "layout-1.1"))[:24],
                    page_width=float(page.page_width or 0.0),
                    page_height=float(page.page_height or 0.0),
                    direction=str(snapshot.get("direction", "ltr"))[:8],
                    block_count=len(blocks),
                    layout_json=json.dumps(snapshot, ensure_ascii=False),
                )
            )
    db.commit()


def enqueue_book_processing(db: Session, book: Book) -> Job:
    settings = get_settings()
    job = Job(
        workspace_id=book.workspace_id,
        book_id=book.id,
        job_type="book_ingest",
        status="queued",
        stage="queued",
        max_attempts=settings.job_max_attempts,
        payload=json.dumps({"book_id": book.id, "source_kind": book.source_kind}),
    )
    db.add(job)
    book.status = "queued"
    book.status_detail = "Waiting for the processing worker"
    db.commit()
    db.refresh(job)
    return job

