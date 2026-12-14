from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel

BOOK_STATUSES = {"pending", "queued", "processing", "ready", "needs_review", "failed"}


class BookOut(ORMModel):
    id: str
    title: str
    author: str
    edition: str
    subject: str
    language: str
    description: str
    source_kind: str
    original_filename: str
    mime_type: str
    size_bytes: int
    page_count: int
    status: str
    status_detail: str
    archived_at: datetime | None
    has_cover: bool = False
    created_at: datetime
    updated_at: datetime


class BookDetail(BookOut):
    sha256: str
    pipeline_version: str


class BookListResponse(BaseModel):
    items: list[BookOut]
    total: int
    limit: int
    offset: int


class BookUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=400)
    author: str | None = Field(default=None, max_length=300)
    edition: str | None = Field(default=None, max_length=120)
    subject: str | None = Field(default=None, max_length=200)
    language: str | None = Field(default=None, pattern="^(auto|ar|en|mixed)$")
    description: str | None = Field(default=None, max_length=5000)


class BookUploadResponse(BaseModel):
    book: BookOut
    job_id: str | None = None


class PageImageUploadResponse(BaseModel):
    added: int
    total_pages: int
    job_id: str | None


class BlockOut(ORMModel):
    id: str
    page_id: str
    page_number: int
    block_type: str
    text: str
    language: str
    confidence: float
    bbox: str
    order_index: int
    needs_review: bool
    data: str


class PageOut(BaseModel):
    id: str
    page_number: int
    width: int
    height: int
    language: str
    extraction_method: str
    confidence: float
    needs_review: bool
    review_reason: str
    char_count: int
    ocr_confidence: float | None
    raw_text: str = ""
    raw_text_original: str = ""
    ocr_candidate: bool = False
    ocr_candidate_reason: str = ""
    ocr_text: str = ""
    ocr_state: str = ""
    corrected_by: str | None = None
    corrected_at: datetime | None = None
    blocks: list[BlockOut]


class LessonOut(ORMModel):
    id: str
    chapter_id: str
    title: str
    order_index: int
    start_page: int
    end_page: int


class ChapterOut(ORMModel):
    id: str
    title: str
    order_index: int
    start_page: int
    end_page: int
    lessons: list[LessonOut] = []


class OutlineOut(BaseModel):
    chapters: list[ChapterOut]
    page_count: int


class SearchHit(BaseModel):
    block_id: str
    page_number: int
    snippet: str
    block_type: str


class SearchResponse(BaseModel):
    query: str
    hits: list[SearchHit]
    total: int


class PageCorrection(BaseModel):
    text: str | None = Field(default=None, max_length=200_000)
    resolve_review: bool = False
    review_note: str = Field(default="", max_length=500)


class JobOut(ORMModel):
    id: str
    job_type: str
    status: str
    stage: str
    progress: int
    attempts: int
    max_attempts: int
    error_code: str
    error_message: str
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    result: str


class BookWorkspaceSummary(BaseModel):
    book: BookOut
    chapters: list[ChapterOut]
    needs_review_pages: list[int]
    jobs: list[JobOut]
