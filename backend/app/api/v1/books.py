from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import RequestContext, audit, client_ip, get_context
from app.core.config import get_settings
from app.core.errors import NotFound, ValidationFailed
from app.core.security import utcnow
from app.database.session import get_db
from app.models import Book
from app.repositories import books as books_repo
from app.schemas.books import (
    BlockOut,
    BookDetail,
    BookListResponse,
    BookOut,
    BookUpdate,
    BookUploadResponse,
    BookWorkspaceSummary,
    ChapterOut,
    JobOut,
    LessonOut,
    OutlineOut,
    PageCorrection,
    PageImageUploadResponse,
    PageOut,
    SearchResponse,
)
from app.security.uploads import read_limited
from app.services import book_service
from app.services.storage import get_storage

router = APIRouter(prefix="/books", tags=["books"])


def _book_out(book: Book, *, detailed: bool = False):
    payload = dict(
        id=book.id,
        title=book.title,
        author=book.author,
        edition=book.edition,
        subject=book.subject,
        language=book.language,
        description=book.description,
        source_kind=book.source_kind,
        original_filename=book.original_filename,
        mime_type=book.mime_type,
        size_bytes=book.size_bytes,
        page_count=book.page_count,
        status=book.status,
        status_detail=book.status_detail,
        archived_at=book.archived_at,
        has_cover=bool(book.cover_path),
        created_at=book.created_at,
        updated_at=book.updated_at,
    )
    if detailed:
        return BookDetail(**payload, sha256=book.sha256, pipeline_version=book.pipeline_version)
    return BookOut(**payload)


def _job_out(job) -> JobOut:  # type: ignore[no-untyped-def]
    return JobOut.model_validate(job)


@router.get("", response_model=BookListResponse)
def list_books(
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
    q: str = Query(default="", max_length=200),
    status: str | None = Query(default=None),
    include_archived: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> BookListResponse:
    if status and status not in {"pending", "queued", "processing", "ready", "needs_review", "failed"}:
        raise ValidationFailed("bad_status", "Unknown status filter.")
    items, total = books_repo.list_books(
        db,
        ctx.workspace.id,
        query=q,
        status=status,
        include_archived=include_archived,
        limit=limit,
        offset=offset,
    )
    return BookListResponse(
        items=[_book_out(book) for book in items], total=total, limit=limit, offset=offset
    )


@router.post("", response_model=BookUploadResponse, status_code=201)
async def upload_pdf(
    request: Request,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
    file: Annotated[UploadFile, File()] = None,  # type: ignore[assignment]
    title: Annotated[str, Form()] = "",
    author: Annotated[str, Form()] = "",
    edition: Annotated[str, Form()] = "",
    subject: Annotated[str, Form()] = "",
    language: Annotated[str, Form()] = "auto",
    description: Annotated[str, Form()] = "",
) -> BookUploadResponse:
    if file is None:
        raise ValidationFailed("missing_file", "Choose a PDF file to upload.")
    settings = get_settings()
    data = read_limited(file.file, settings.max_pdf_bytes)
    book, job_id = book_service.create_pdf_book(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        data=data,
        filename=file.filename or "book.pdf",
        metadata=book_service.BookMetadata(
            title=title,
            author=author,
            edition=edition,
            subject=subject,
            language=language,
            description=description,
        ),
    )
    audit(
        db,
        action="book.upload_pdf",
        user_id=ctx.user.id,
        workspace_id=ctx.workspace.id,
        target_type="book",
        target_id=book.id,
        meta={"pages": book.page_count, "bytes": book.size_bytes},
        ip=client_ip(request),
    )
    return BookUploadResponse(book=_book_out(book), job_id=job_id)


@router.post("/photos", response_model=BookUploadResponse, status_code=201)
async def upload_photos(
    request: Request,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
    files: Annotated[list[UploadFile], File()] = None,  # type: ignore[assignment]
    title: Annotated[str, Form()] = "",
    author: Annotated[str, Form()] = "",
    edition: Annotated[str, Form()] = "",
    subject: Annotated[str, Form()] = "",
    language: Annotated[str, Form()] = "auto",
    description: Annotated[str, Form()] = "",
) -> BookUploadResponse:
    if not files:
        raise ValidationFailed("missing_files", "Choose at least one page photograph.")
    settings = get_settings()
    if len(files) > settings.max_upload_pages:
        raise ValidationFailed("too_many_files", "Too many photographs in one upload.")
    payload: list[tuple[str, bytes]] = []
    for upload in files:
        payload.append((upload.filename or "page.jpg", read_limited(upload.file, settings.max_image_bytes)))
    book, job_id = book_service.create_photo_book(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        images=payload,
        metadata=book_service.BookMetadata(
            title=title,
            author=author,
            edition=edition,
            subject=subject,
            language=language,
            description=description,
        ),
    )
    audit(
        db,
        action="book.upload_photos",
        user_id=ctx.user.id,
        workspace_id=ctx.workspace.id,
        target_type="book",
        target_id=book.id,
        meta={"pages": len(payload)},
        ip=client_ip(request),
    )
    return BookUploadResponse(book=_book_out(book), job_id=job_id)


@router.get("/{book_id}", response_model=BookDetail)
def get_book(
    book_id: str,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
) -> BookDetail:
    book = books_repo.get_book(db, ctx.workspace.id, book_id)
    return _book_out(book, detailed=True)  # type: ignore[return-value]


@router.patch("/{book_id}", response_model=BookOut)
def update_book(
    book_id: str,
    payload: BookUpdate,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
) -> BookOut:
    book = books_repo.get_book(db, ctx.workspace.id, book_id)
    for field in ("title", "author", "edition", "subject", "language", "description"):
        value = getattr(payload, field)
        if value is not None:
            setattr(book, field, value.strip())
    if not book.title.strip():
        raise ValidationFailed("missing_title", "A book title is required.")
    db.commit()
    db.refresh(book)
    return _book_out(book)


@router.post("/{book_id}/archive", response_model=BookOut)
def archive_book(
    book_id: str,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
) -> BookOut:
    book = books_repo.get_book(db, ctx.workspace.id, book_id)
    from app.core.security import utcnow

    book.archived_at = utcnow()
    db.commit()
    db.refresh(book)
    return _book_out(book)


@router.post("/{book_id}/unarchive", response_model=BookOut)
def unarchive_book(
    book_id: str,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
) -> BookOut:
    book = books_repo.get_book(db, ctx.workspace.id, book_id, include_deleted=True)
    book.archived_at = None
    db.commit()
    db.refresh(book)
    return _book_out(book)


@router.post("/{book_id}/restore", response_model=BookOut)
def restore_book(
    book_id: str,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
) -> BookOut:
    book = books_repo.get_book(db, ctx.workspace.id, book_id, include_deleted=True)
    book.deleted_at = None
    db.commit()
    db.refresh(book)
    return _book_out(book)


@router.delete("/{book_id}")
def delete_book(
    book_id: str,
    request: Request,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
) -> dict:
    book = books_repo.get_book(db, ctx.workspace.id, book_id)
    from app.core.security import utcnow

    book.deleted_at = utcnow()
    db.commit()
    audit(
        db,
        action="book.soft_delete",
        user_id=ctx.user.id,
        workspace_id=ctx.workspace.id,
        target_type="book",
        target_id=book.id,
        ip=client_ip(request),
    )
    return {"message": "Book moved to trash. The original file is preserved."}


@router.get("/{book_id}/cover")
def book_cover(
    book_id: str,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
) -> Response:
    book = books_repo.get_book(db, ctx.workspace.id, book_id, include_deleted=True)
    storage = get_storage()
    if book.cover_path and storage.exists(book.cover_path):
        return Response(
            content=storage.absolute(book.cover_path).read_bytes(),
            media_type="image/png",
            headers={"Cache-Control": "private, max-age=86400"},
        )
    if book.source_kind == "pdf" and book.storage_path and book.page_count:
        png = book_service.image_bytes_for_page(db, book, 1, dpi=90)
        return Response(content=png, media_type="image/png")
    raise NotFound("cover")


@router.get("/{book_id}/file")
def book_file(
    book_id: str,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
) -> Response:
    book = books_repo.get_book(db, ctx.workspace.id, book_id, include_deleted=True)
    if book.source_kind != "pdf" or not book.storage_path:
        raise ValidationFailed("no_pdf", "This book has no PDF original.")
    path = get_storage().absolute(book.storage_path)
    return Response(
        content=path.read_bytes(),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{book.original_filename or "book.pdf"}"',
            "Cache-Control": "private, max-age=3600",
        },
    )


@router.post("/{book_id}/pages", response_model=PageImageUploadResponse)
async def add_pages(
    book_id: str,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
    files: Annotated[list[UploadFile], File()] = None,  # type: ignore[assignment]
) -> PageImageUploadResponse:
    if not files:
        raise ValidationFailed("missing_files", "Choose at least one page photograph.")
    book = books_repo.get_book(db, ctx.workspace.id, book_id)
    settings = get_settings()
    payload = [
        (upload.filename or "page.jpg", read_limited(upload.file, settings.max_image_bytes))
        for upload in files
    ]
    added, job_id = book_service.add_photo_pages(db, book, payload)
    return PageImageUploadResponse(added=added, total_pages=book.page_count, job_id=job_id)


@router.get("/{book_id}/pages/{page_number}/image")
def page_image(
    book_id: str,
    page_number: int,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
    dpi: int = Query(default=0, ge=0, le=300),
) -> Response:
    book = books_repo.get_book(db, ctx.workspace.id, book_id)
    if page_number < 1:
        raise NotFound("page")
    data = book_service.image_bytes_for_page(db, book, page_number, dpi=dpi or None)
    return Response(
        content=data, media_type="image/png", headers={"Cache-Control": "private, max-age=3600"}
    )


def _block_out(block) -> BlockOut:  # type: ignore[no-untyped-def]
    return BlockOut.model_validate(block)


@router.get("/{book_id}/pages/{page_number}", response_model=PageOut)
def page_detail(
    book_id: str,
    page_number: int,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
) -> PageOut:
    book = books_repo.get_book(db, ctx.workspace.id, book_id)
    page = books_repo.get_page(db, book, page_number)
    if page is None:
        raise NotFound("page")
    blocks = books_repo.blocks_for_page(db, page.id)
    return PageOut(
        id=page.id,
        page_number=page.page_number,
        width=page.width,
        height=page.height,
        language=page.language,
        extraction_method=page.extraction_method,
        confidence=page.confidence,
        needs_review=page.needs_review,
        review_reason=page.review_reason,
        char_count=page.char_count,
        ocr_confidence=page.ocr_confidence,
        raw_text=page.raw_text,
        raw_text_original=page.raw_text_original or "",
        ocr_candidate=page.ocr_candidate,
        ocr_candidate_reason=page.ocr_candidate_reason,
        ocr_text=page.ocr_text or "",
        ocr_state=page.ocr_state,
        corrected_by=page.corrected_by,
        corrected_at=page.corrected_at,
        blocks=[_block_out(block) for block in blocks],
    )


@router.patch("/{book_id}/pages/{page_number}", response_model=PageOut)
def correct_page(
    book_id: str,
    page_number: int,
    payload: PageCorrection,
    request: Request,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
) -> PageOut:
    book = books_repo.get_book(db, ctx.workspace.id, book_id)
    page = books_repo.get_page(db, book, page_number)
    if page is None:
        raise NotFound("page")
    if payload.text is not None:
        book_service.insert_manual_page_text(db, page, payload.text)
        page.corrected_by = ctx.user.id
        page.corrected_at = utcnow()
        db.commit()
        audit(
            db,
            action="page.manual_text",
            user_id=ctx.user.id,
            workspace_id=ctx.workspace.id,
            target_type="book_page",
            target_id=page.id,
            meta={"page": page_number, "chars": len(payload.text)},
            ip=client_ip(request),
        )
    if payload.resolve_review:
        page.needs_review = False
        page.review_reason = payload.review_note or "Reviewed by professor"
        page.ocr_candidate = False
        page.ocr_state = "reviewed"
        page.corrected_by = ctx.user.id
        page.corrected_at = utcnow()
        db.commit()
        audit(
            db,
            action="page.resolve_review",
            user_id=ctx.user.id,
            workspace_id=ctx.workspace.id,
            target_type="book_page",
            target_id=page.id,
            meta={"page": page_number, "note": payload.review_note},
            ip=client_ip(request),
        )
        db.refresh(book)
        remaining = books_repo.pages_needing_review(db, book.id)
        book.status = "needs_review" if remaining else "ready"
        book.status_detail = f"{len(remaining)} page(s) still need review" if remaining else "Reviewed"
        db.commit()
    db.refresh(page)
    blocks = books_repo.blocks_for_page(db, page.id)
    return PageOut(
        id=page.id,
        page_number=page.page_number,
        width=page.width,
        height=page.height,
        language=page.language,
        extraction_method=page.extraction_method,
        confidence=page.confidence,
        needs_review=page.needs_review,
        review_reason=page.review_reason,
        char_count=page.char_count,
        ocr_confidence=page.ocr_confidence,
        raw_text=page.raw_text,
        raw_text_original=page.raw_text_original or "",
        ocr_candidate=page.ocr_candidate,
        ocr_candidate_reason=page.ocr_candidate_reason,
        ocr_text=page.ocr_text or "",
        ocr_state=page.ocr_state,
        corrected_by=page.corrected_by,
        corrected_at=page.corrected_at,
        blocks=[_block_out(block) for block in blocks],
    )


@router.get("/{book_id}/outline", response_model=OutlineOut)
def book_outline(
    book_id: str,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
) -> OutlineOut:
    book = books_repo.get_book(db, ctx.workspace.id, book_id)
    chapters = books_repo.list_chapters(db, book.id)
    return OutlineOut(
        chapters=[
            ChapterOut(
                id=chapter.id,
                title=chapter.title,
                order_index=chapter.order_index,
                start_page=chapter.start_page,
                end_page=chapter.end_page,
                lessons=[
                    LessonOut(
                        id=lesson.id,
                        chapter_id=lesson.chapter_id,
                        title=lesson.title,
                        order_index=lesson.order_index,
                        start_page=lesson.start_page,
                        end_page=lesson.end_page,
                    )
                    for lesson in chapter.lessons
                ],
            )
            for chapter in chapters
        ],
        page_count=book.page_count,
    )


@router.get("/{book_id}/search", response_model=SearchResponse)
def search_in_book(
    book_id: str,
    q: str = Query(min_length=2, max_length=120),
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
) -> SearchResponse:
    book = books_repo.get_book(db, ctx.workspace.id, book_id)
    hits = books_repo.search_blocks(db, ctx.workspace.id, book.id, q)
    return SearchResponse(
        query=q,
        hits=[
            {
                "block_id": hit.block_id,
                "page_number": hit.page_number,
                "snippet": hit.snippet,
                "block_type": hit.block_type,
            }
            for hit in hits
        ],
        total=len(hits),
    )


@router.get("/{book_id}/jobs", response_model=list[JobOut])
def book_jobs(
    book_id: str,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
) -> list[JobOut]:
    book = books_repo.get_book(db, ctx.workspace.id, book_id)
    return [_job_out(job) for job in books_repo.jobs_for_book(db, book.id)]


@router.post("/{book_id}/reprocess", response_model=BookUploadResponse)
def reprocess_book(
    book_id: str,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
) -> BookUploadResponse:
    from app.services import processing as processing_service

    book = books_repo.get_book(db, ctx.workspace.id, book_id)
    job = processing_service.enqueue_book_processing(db, book)
    db.refresh(book)
    return BookUploadResponse(book=_book_out(book), job_id=job.id)


@router.get("/{book_id}/workspace", response_model=BookWorkspaceSummary)
def book_workspace(
    book_id: str,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
) -> BookWorkspaceSummary:
    book = books_repo.get_book(db, ctx.workspace.id, book_id)
    chapters = books_repo.list_chapters(db, book.id)
    return BookWorkspaceSummary(
        book=_book_out(book),
        chapters=[
            ChapterOut(
                id=chapter.id,
                title=chapter.title,
                order_index=chapter.order_index,
                start_page=chapter.start_page,
                end_page=chapter.end_page,
                lessons=[
                    LessonOut(
                        id=lesson.id,
                        chapter_id=lesson.chapter_id,
                        title=lesson.title,
                        order_index=lesson.order_index,
                        start_page=lesson.start_page,
                        end_page=lesson.end_page,
                    )
                    for lesson in chapter.lessons
                ],
            )
            for chapter in chapters
        ],
        needs_review_pages=books_repo.pages_needing_review(db, book.id),
        jobs=[_job_out(job) for job in books_repo.jobs_for_book(db, book.id)],
    )
