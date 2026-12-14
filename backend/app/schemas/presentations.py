from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

SlideLayout = Literal[
    "title",
    "title_content",
    "bullets",
    "two_column",
    "comparison",
    "quote",
    "section",
    "image_side",
    "references",
]

ElementType = Literal["heading", "text", "bullets", "table", "image", "quote", "caption"]

ClaimStatus = Literal[
    "verified",
    "partially_supported",
    "unsupported",
    "conflicting",
    "needs_human_review",
]


class SourceRef(BaseModel):
    book_id: str
    page_number: int
    block_id: str | None = None
    snippet: str = ""


class TableData(BaseModel):
    headers: list[str] = Field(default_factory=list)
    rows: list[list[str]] = Field(default_factory=list)


class SlideElement(BaseModel):
    id: str
    type: ElementType
    text: str = ""
    items: list[str] = Field(default_factory=list)
    table: TableData | None = None
    image_url: str = ""
    asset_id: str | None = None
    attribution: str = ""
    level: int = Field(default=0, ge=0, le=4)
    x: float = Field(default=0, ge=0, le=100)
    y: float = Field(default=0, ge=0, le=100)
    w: float = Field(default=100, gt=0, le=100)
    h: float = Field(default=0, ge=0, le=100)
    align: Literal["start", "center", "end"] = "start"
    claim_ids: list[str] = Field(default_factory=list)
    # True for labels/instructions that are not factual claims (titles, section names,
    # professor-provided objectives). They never create claims and never block export.
    claim_exempt: bool = False


class SlideModel(BaseModel):
    id: str
    order_index: int = Field(ge=0)
    layout: SlideLayout = "title_content"
    title: str = Field(default="", max_length=400)
    elements: list[SlideElement] = Field(default_factory=list)
    notes: str = ""
    sources: list[SourceRef] = Field(default_factory=list)
    claim_ids: list[str] = Field(default_factory=list)
    is_title_slide: bool = False


class DeckModel(BaseModel):
    title: str
    subtitle: str = ""
    language: Literal["ar", "en"] = "ar"
    theme: Literal["academic_classic", "modern_minimal", "scientific_visual"] = "academic_classic"
    professor_name: str = ""
    university_name: str = ""
    slides: list[SlideModel]
    references: list[SourceRef] = Field(default_factory=list)


class PresentationConfig(BaseModel):
    title: str = Field(min_length=1, max_length=400)
    subtitle: str = Field(default="", max_length=400)
    language: Literal["ar", "en"] = "ar"
    academic_level: Literal["undergraduate", "graduate", "postgraduate", "professional"] = (
        "undergraduate"
    )
    slide_count: int = Field(default=10, ge=2, le=40)
    theme: Literal["academic_classic", "modern_minimal", "scientific_visual"] = "academic_classic"
    learning_objectives: list[str] = Field(default_factory=list, max_length=12)
    additional_instructions: str = Field(default="", max_length=2000)
    professor_name: str = Field(default="", max_length=200)
    university_name: str = Field(default="", max_length=200)
    citation_style: Literal["page", "author_page", "footnote"] = "page"
    lesson_ids: list[str] = Field(min_length=1, max_length=30)
    include_references_slide: bool = True


class PresentationOut(BaseModel):
    id: str
    title: str
    subtitle: str
    language: str
    academic_level: str
    theme: str
    professor_name: str
    university_name: str
    generation_mode: str
    status: str
    book_id: str | None
    slide_count: int
    created_at: datetime
    updated_at: datetime
    verification_summary: VerificationSummary | None = None


class PresentationDetail(PresentationOut):
    slides: list[SlideModel]
    config: dict = {}


class SlideUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=400)
    layout: SlideLayout | None = None
    elements: list[SlideElement] | None = None
    notes: str | None = Field(default=None, max_length=20_000)


class SlideCreate(BaseModel):
    after_index: int = Field(ge=0)
    title: str = Field(default="New slide", max_length=400)
    layout: SlideLayout = "title_content"


class ReorderRequest(BaseModel):
    slide_ids: list[str] = Field(min_length=1)


class ThemeUpdate(BaseModel):
    theme: Literal["academic_classic", "modern_minimal", "scientific_visual"]


class SourceRefOut(BaseModel):
    block_id: str | None
    page_number: int | None
    snippet: str


class ClaimOut(BaseModel):
    id: str
    slide_id: str
    text: str
    origin: str
    element_id: str
    status: ClaimStatus = "needs_human_review"
    explanation: str = ""
    evidence_text: str = ""
    source_pages: list[int] = []
    method: str = "rule_check_v1"
    checked_at: datetime | None = None
    resolution: str = ""
    resolution_note: str = ""


class VerificationSummary(BaseModel):
    total: int
    verified: int
    partially_supported: int
    unsupported: int
    conflicting: int
    needs_human_review: int
    blocking: int
    export_allowed: bool


class VerificationReportOut(BaseModel):
    presentation_id: str
    summary: VerificationSummary
    claims: list[ClaimOut]
    generated_at: datetime
    book_title: str = ""


class ResolveClaimRequest(BaseModel):
    resolution: Literal["accepted_as_external", "accepted_with_edit", "dismissed"]
    note: str = Field(default="", max_length=1000)
    new_text: str | None = Field(default=None, max_length=4000)


class VersionOut(BaseModel):
    id: str
    version: int
    note: str
    created_at: datetime


class ChatEditRequest(BaseModel):
    instruction: str = Field(min_length=3, max_length=2000)
    slide_id: str | None = None


class ChatEditPreview(BaseModel):
    instruction: str
    provider: str
    available: bool
    message: str = ""
    preview_slides: list[SlideModel] = []
    changed_slide_ids: list[str] = []


PresentationOut.model_rebuild()
