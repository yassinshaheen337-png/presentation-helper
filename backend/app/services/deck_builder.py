"""Structured deck builder.

Default generation is deterministic and extractive: every bullet is a sentence taken from
a real content block, and every slide carries the page ids it came from. When an AI
provider is configured it may only *rewrite* these sentences; it never adds facts, and its
output is marked as an ai_rewrite claim and verified separately.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field

from app.integrations.documents.pdf import detect_language
from app.models import ContentBlock, Lesson
from app.schemas.presentations import (
    DeckModel,
    SlideElement,
    SlideModel,
    SourceRef,
    TableData,
)

SENTENCE_SPLIT = re.compile(r"(?<=[\.\!\?؟।])\s+|\n+")
BULLET_CLEAN = re.compile(
    r"^([•●▪◦‣\-–—*]|\d{1,2}[\.\)]|[أ-ي][\.\)])\s+"
)
MAX_BULLET_CHARS = 260
ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
LATIN_RE = re.compile(r"[A-Za-z]")


@dataclass(slots=True)
class ClaimDraft:
    text: str
    origin: str
    element_id: str
    block_id: str | None
    page_id: str | None
    page_number: int | None
    snippet: str


@dataclass(slots=True)
class BuiltDeck:
    deck: DeckModel
    claims: list[ClaimDraft] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def sentences(text: str, *, language: str) -> list[str]:
    cleaned = re.sub(r"\s+", " ", text or "").strip()
    if not cleaned:
        return []
    parts = [p.strip() for p in SENTENCE_SPLIT.split(cleaned) if p and p.strip()]
    out: list[str] = []
    for part in parts:
        part = BULLET_CLEAN.sub("", part).strip()
        if len(part) < 3:
            continue
        if len(part) > MAX_BULLET_CHARS:
            truncated = part[:MAX_BULLET_CHARS]
            cut = truncated.rfind(" ")
            if cut > 120:
                truncated = truncated[:cut]
            part = truncated.rstrip(",;، ") + "…"
        out.append(part)
    return out


def _slide_id() -> str:
    return f"sl_{uuid.uuid4().hex[:12]}"


def _el_id() -> str:
    return f"el_{uuid.uuid4().hex[:10]}"


def _bullets_element(items: list[str], claim_ids: list[str]) -> SlideElement:
    return SlideElement(
        id=_el_id(),
        type="bullets",
        items=items,
        claim_ids=claim_ids,
        x=6,
        y=26,
        w=88,
        h=58,
    )


@dataclass(slots=True)
class _Section:
    title: str
    blocks: list[ContentBlock] = field(default_factory=list)
    lesson: Lesson | None = None


def _sections_for_lesson(blocks: list[ContentBlock], lesson: Lesson) -> list[_Section]:
    sections: list[_Section] = []
    current = _Section(title=lesson.title, lesson=lesson)
    for block in blocks:
        if block.block_type == "heading" and len(block.text.strip()) <= 140:
            if current.blocks:
                sections.append(current)
            current = _Section(title=block.text.strip()[:180], lesson=lesson)
            continue
        current.blocks.append(block)
    if current.blocks or not sections:
        sections.append(current)
    return sections


def _claim_for(
    text: str, block: ContentBlock, element_id: str, origin: str = "source_extract"
) -> ClaimDraft:
    return ClaimDraft(
        text=text,
        origin=origin,
        element_id=element_id,
        block_id=block.id,
        page_id=block.page_id,
        page_number=block.page_number,
        snippet=block.text[:400],
    )


def _content_slides_from_section(
    section: _Section,
    *,
    max_bullets: int,
    layout: str = "bullets",
) -> tuple[list[SlideModel], list[ClaimDraft]]:
    slides: list[SlideModel] = []
    claims: list[ClaimDraft] = []

    headings = [b for b in section.blocks if b.block_type == "heading"]
    paragraphs = [b for b in section.blocks if b.block_type in {"paragraph", "list_item"}]
    tables = [b for b in section.blocks if b.block_type == "table"]

    # A table gets its own slide when it is the only substantial content.
    if tables and not paragraphs:
        for table in tables[:2]:
            slide_id = _slide_id()
            headers, rows = _parse_table(table.text)
            element = SlideElement(
                id=_el_id(),
                type="table",
                table=TableData(headers=headers, rows=rows),
                x=6,
                y=24,
                w=88,
                h=60,
            )
            claim = _claim_for(table.text[:400], table, element.id)
            element.claim_ids = [element.id]
            claims.append(claim)
            slides.append(
                SlideModel(
                    id=slide_id,
                    order_index=0,
                    layout="title_content",
                    title=(headings[0].text if headings else section.title)[:180],
                    elements=[element],
                    sources=[
                        SourceRef(
                            book_id=table.book_id,
                            page_number=table.page_number,
                            block_id=table.id,
                            snippet=table.text[:200],
                        )
                    ],
                    claim_ids=[element.id],
                )
            )
        return slides, claims

    pending: list[str] = []
    pending_claims: list[ClaimDraft] = []

    def flush() -> None:
        nonlocal pending, pending_claims
        if not pending:
            return
        element = _bullets_element(pending, [])
        for claim in pending_claims:
            claim.element_id = element.id
        element.claim_ids = [element.id]
        pages: dict[int, SourceRef] = {}
        for claim in pending_claims:
            if claim.page_number is not None:
                pages.setdefault(
                    claim.page_number,
                    SourceRef(
                        book_id=section.lesson.book_id if section.lesson else "",
                        page_number=claim.page_number,
                        block_id=claim.block_id,
                        snippet=claim.snippet[:200],
                    ),
                )
        slides.append(
            SlideModel(
                id=_slide_id(),
                order_index=0,
                layout=layout,
                title=section.title[:180] or "Content",
                elements=[element],
                sources=list(pages.values()),
                claim_ids=sorted({c.element_id for c in pending_claims}),
            )
        )
        claims.extend(pending_claims)
        pending = []
        pending_claims = []

    for block in paragraphs:
        for sentence in sentences(block.text, language=block.language):
            if len(pending) >= max_bullets:
                flush()
            scratch_id = _el_id()
            claim = _claim_for(sentence, block, scratch_id)
            pending.append(sentence)
            pending_claims.append(claim)
    flush()
    return slides, claims


def _parse_table(text: str) -> tuple[list[str], list[list[str]]]:
    lines = [ln for ln in text.split("\n") if ln.strip()]
    grid: list[list[str]] = []
    for line in lines[:12]:
        cells = re.split(r"\s{2,}|\t+|\s\|\s", line.strip())
        cells = [c.strip() for c in cells if c.strip()]
        if len(cells) >= 2:
            grid.append(cells[:6])
    if not grid:
        return ([], [[text.strip()[:300]]])
    width = max(len(row) for row in grid)
    headers = grid[0] + [""] * (width - len(grid[0]))
    rows = [row + [""] * (width - len(row)) for row in grid[1:]]
    return headers, rows


def build_deck(
    *,
    title: str,
    subtitle: str,
    language: str,
    theme: str,
    professor_name: str,
    university_name: str,
    learning_objectives: list[str],
    slide_count: int,
    book_title: str,
    book_id: str,
    lessons: list[Lesson],
    blocks_by_lesson: dict[str, list[ContentBlock]],
    include_references: bool = True,
) -> BuiltDeck:
    claims: list[ClaimDraft] = []
    warnings: list[str] = []
    slides: list[SlideModel] = []

    title_slide = SlideModel(
        id=_slide_id(),
        order_index=0,
        layout="title",
        title=title,
        is_title_slide=True,
        elements=[
            SlideElement(id=_el_id(), type="heading", text=title, x=8, y=30, w=84, h=18, align="center", claim_exempt=True),
            SlideElement(
                id=_el_id(),
                type="text",
                text=subtitle or book_title,
                x=8,
                y=50,
                w=84,
                h=10,
                align="center",
                claim_exempt=True,
            ),
            SlideElement(
                id=_el_id(),
                type="caption",
                text=" — ".join(x for x in [professor_name, university_name] if x),
                x=8,
                y=62,
                w=84,
                h=8,
                align="center",
                claim_exempt=True,
            ),
        ],
        sources=[],
    )
    slides.append(title_slide)

    if learning_objectives:
        element = _bullets_element(
            [obj.strip() for obj in learning_objectives if obj.strip()][:8], []
        )
        element.claim_exempt = True
        slides.append(
            SlideModel(
                id=_slide_id(),
                order_index=0,
                layout="bullets",
                title="Learning objectives" if language == "en" else "أهداف التعلم",
                elements=[element],
                sources=[],
                notes="Objectives provided by the professor; not book claims.",
            )
        )

    usable_lessons = [lesson for lesson in lessons if blocks_by_lesson.get(lesson.id)]
    if not usable_lessons:
        warnings.append("No extracted content was found for the selected lessons.")
        usable_lessons = []

    sections: list[_Section] = []
    for lesson in usable_lessons:
        sections.extend(_sections_for_lesson(blocks_by_lesson.get(lesson.id, []), lesson))

    fixed_slides = len(slides) + (1 if include_references else 0)
    content_budget = max(0, slide_count - fixed_slides)
    if content_budget <= 0 and sections:
        warnings.append("Slide budget is smaller than required sections; content may be trimmed.")
        content_budget = 1

    # One section title slide per lesson, then content slides.
    lesson_sections: dict[str, list[_Section]] = {}
    for section in sections:
        key = section.lesson.id if section.lesson else "none"
        lesson_sections.setdefault(key, []).append(section)

    ordered_keys = [lesson.id for lesson in usable_lessons]
    per_lesson_budget = max(1, content_budget // max(len(ordered_keys), 1))

    for key in ordered_keys:
        lesson = next((lesson for lesson in usable_lessons if lesson.id == key), None)
        group = lesson_sections.get(key, [])
        if not group:
            continue
        if lesson is not None:
            slides.append(
                SlideModel(
                    id=_slide_id(),
                    order_index=0,
                    layout="section",
                    title=lesson.title[:180],
                    elements=[
                        SlideElement(
                            id=_el_id(),
                            type="heading",
                            text=lesson.title[:180],
                            x=10,
                            y=38,
                            w=80,
                            h=16,
                            align="center",
                            claim_exempt=True,
                        ),
                        SlideElement(
                            id=_el_id(),
                            type="caption",
                            text=(
                                f"Pages {lesson.start_page}–{lesson.end_page}"
                                if language == "en"
                                else f"الصفحات {lesson.start_page}–{lesson.end_page}"
                            ),
                            x=10,
                            y=56,
                            w=80,
                            h=8,
                            align="center",
                            claim_exempt=True,
                        ),
                    ],
                    sources=[
                        SourceRef(book_id=lesson.book_id, page_number=lesson.start_page, snippet="")
                    ],
                )
            )
        spent = 0
        for section in group:
            if spent >= per_lesson_budget:
                break
            produced, section_claims = _content_slides_from_section(
                section, max_bullets=4 if language == "ar" else 5
            )
            if not produced:
                continue
            produced = produced[: max(1, per_lesson_budget - spent)]
            slides.extend(produced)
            claims.extend(section_claims)
            spent += len(produced)

    if include_references:
        refs: dict[int, SourceRef] = {}
        for claim in claims:
            if claim.page_number is not None:
                refs.setdefault(
                    claim.page_number,
                    SourceRef(
                        book_id=book_id,
                        page_number=claim.page_number,
                        block_id=claim.block_id,
                        snippet=claim.snippet[:160],
                    ),
                )
        reference_items = [
            (f"p. {ref.page_number} — {ref.snippet}" if language == "en" else f"ص {ref.page_number} — {ref.snippet}")
            for ref in sorted(refs.values(), key=lambda r: r.page_number)[:24]
        ]
        if reference_items:
            slides.append(
                SlideModel(
                    id=_slide_id(),
                    order_index=0,
                    layout="references",
                    title="References" if language == "en" else "المراجع",
                    elements=[
                        SlideElement(
                            id=_el_id(),
                            type="bullets",
                            items=reference_items,
                            x=6,
                            y=24,
                            w=88,
                            h=62,
                        )
                    ],
                    sources=sorted(refs.values(), key=lambda r: r.page_number)[:24],
                )
            )

    if len(slides) > slide_count + 2:
        slides = slides[: slide_count + 2]

    for index, slide in enumerate(slides):
        slide.order_index = index

    deck = DeckModel(
        title=title,
        subtitle=subtitle,
        language="ar" if language == "ar" else "en",
        theme=theme,
        professor_name=professor_name,
        university_name=university_name,
        slides=slides,
        references=[],
    )
    return BuiltDeck(deck=deck, claims=claims, warnings=warnings)


def detect_content_language(text: str) -> str:
    return detect_language(text)


def _has_arabic(text: str) -> bool:
    return bool(ARABIC_RE.search(text))


def _has_latin(text: str) -> bool:
    return bool(LATIN_RE.search(text))
