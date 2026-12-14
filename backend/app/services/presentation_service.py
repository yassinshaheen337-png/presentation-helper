from __future__ import annotations

import json
import uuid

from pydantic import ValidationError as PydanticValidationError
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core.errors import NotFound, ValidationFailed, VerificationBlocked
from app.core.security import utcnow
from app.integrations.ai.provider import AIProvider
from app.integrations.presentations.pptx_export import export_filename, pptx_bytes
from app.models import (
    Book,
    BookPage,
    ContentBlock,
    EvidenceLink,
    Lesson,
    Presentation,
    PresentationVersion,
    Slide,
    SlideClaim,
    VerificationReport,
)
from app.repositories import books as books_repo
from app.repositories import presentations as pres_repo
from app.schemas.presentations import (
    ClaimOut,
    DeckModel,
    PresentationConfig,
    SlideElement,
    SlideModel,
    SlideUpdate,
    SourceRef,
    VerificationSummary,
)
from app.services import verification as verify
from app.services.deck_builder import build_deck
from app.services.storage import get_storage


def _page_evidence_state(
    db: Session, page_id: str | None, book_id: str | None
) -> tuple[bool, int | None, bool, str]:
    """Return ``(openable, page_number, eligible, reason)`` for an evidence page.

    A page whose text layer is flagged for review, routed to OCR, or produced by
    OCR is not valid evidence until a human has validated it. The rendered page
    image still makes the source openable for the reviewer.
    """
    if not page_id:
        return False, None, False, "No source page is linked"
    page = db.get(BookPage, page_id)
    if page is None:
        return False, None, False, "The linked source page no longer exists"
    book = db.get(Book, page.book_id)
    if book is None or (book_id and book.id != book_id):
        return False, page.page_number, False, "The source page belongs to another book"
    openable = bool(page.image_path or book.storage_path)
    if page.needs_review:
        return openable, page.page_number, False, f"Page {page.page_number} needs review"
    if page.ocr_candidate:
        return openable, page.page_number, False, f"Page {page.page_number} is an OCR candidate"
    if page.extraction_method in {"ocr", "none"}:
        return (
            openable,
            page.page_number,
            False,
            f"Page {page.page_number} has OCR/unreviewed text",
        )
    return openable, page.page_number, True, ""


def _persist_deck(
    db: Session, presentation: Presentation, deck: DeckModel, claims_by_slide: list[list]
) -> None:
    db.execute(delete(Slide).where(Slide.presentation_id == presentation.id))
    db.flush()
    for index, slide_model in enumerate(deck.slides):
        slide = Slide(
            presentation_id=presentation.id,
            order_index=index,
            layout=slide_model.layout,
            title=slide_model.title,
            elements=json.dumps([e.model_dump() for e in slide_model.elements], ensure_ascii=False),
            sources=json.dumps([s.model_dump() for s in slide_model.sources], ensure_ascii=False),
            notes=slide_model.notes,
            is_title_slide=slide_model.is_title_slide,
        )
        db.add(slide)
        db.flush()
        for draft in claims_by_slide[index]:
            claim = SlideClaim(
                slide_id=slide.id,
                text=draft.text,
                origin=draft.origin,
                element_id=draft.element_id,
            )
            db.add(claim)
            db.flush()
            if draft.page_number is not None:
                db.add(
                    EvidenceLink(
                        claim_id=claim.id,
                        block_id=draft.block_id,
                        page_id=draft.page_id,
                        page_number=draft.page_number,
                        snippet=draft.snippet,
                    )
                )
    db.commit()
    db.expire(presentation, ["slides"])


def create_presentation(
    db: Session,
    *,
    workspace_id: str,
    user_id: str,
    config: PresentationConfig,
    ai_provider: AIProvider | None = None,
) -> Presentation:
    lessons: list[Lesson] = []
    for lesson_id in config.lesson_ids:
        candidate = db.get(Lesson, lesson_id)
        if candidate is None:
            continue
        book = db.get(Book, candidate.book_id)
        if book is None or book.workspace_id != workspace_id or book.deleted_at is not None:
            continue
        lessons.append(candidate)
    if not lessons:
        raise ValidationFailed("lesson_missing", "Select at least one valid lesson from your books.")

    book_ids = {lesson.book_id for lesson in lessons}
    if len(book_ids) > 1:
        raise ValidationFailed(
            "multi_book", "A presentation can only cite one book at a time. Select lessons from one book."
        )
    book = db.get(Book, next(iter(book_ids)))
    if book is None or book.workspace_id != workspace_id:
        raise NotFound("book")

    blocks_by_lesson: dict[str, list[ContentBlock]] = {}
    for lesson in lessons:
        blocks_by_lesson[lesson.id] = books_repo.blocks_for_pages(
            db, book.id, lesson.start_page, lesson.end_page, limit=600
        )

    built = build_deck(
        title=config.title,
        subtitle=config.subtitle,
        language=config.language,
        theme=config.theme,
        professor_name=config.professor_name,
        university_name=config.university_name,
        learning_objectives=config.learning_objectives,
        slide_count=config.slide_count,
        book_title=book.title,
        book_id=book.id,
        lessons=lessons,
        blocks_by_lesson=blocks_by_lesson,
        include_references=config.include_references_slide,
    )

    presentation = Presentation(
        workspace_id=workspace_id,
        created_by=user_id,
        book_id=book.id,
        title=config.title,
        subtitle=config.subtitle,
        language=config.language,
        academic_level=config.academic_level,
        theme=config.theme,
        config=json.dumps(config.model_dump(), ensure_ascii=False),
        professor_name=config.professor_name,
        university_name=config.university_name,
        generation_mode="deterministic",
    )
    db.add(presentation)
    db.flush()

    claims_by_slide: list[list] = [[] for _ in built.deck.slides]
    index_by_slide_id = {slide.id: i for i, slide in enumerate(built.deck.slides)}
    for claim in built.claims:
        for _slide_index, slide in enumerate(built.deck.slides):
            if any(el.id == claim.element_id for el in slide.elements):
                claims_by_slide[index_by_slide_id[slide.id]].append(claim)
                break

    _persist_deck(db, presentation, built.deck, claims_by_slide)
    _snapshot(db, presentation, note="Generated from source lessons", user_id=user_id)
    verify_presentation(db, presentation)
    db.commit()
    db.refresh(presentation)
    return presentation


def deck_from_presentation(presentation: Presentation) -> DeckModel:
    slides: list[SlideModel] = []
    for slide in sorted(presentation.slides, key=lambda s: s.order_index):
        try:
            elements = [SlideElement.model_validate(e) for e in json.loads(slide.elements or "[]")]
        except (PydanticValidationError, json.JSONDecodeError) as exc:
            raise ValidationFailed(
                "corrupt_slide", f"Slide {slide.order_index + 1} contains invalid data."
            ) from exc
        try:
            sources = [SourceRef.model_validate(s) for s in json.loads(slide.sources or "[]")]
        except (PydanticValidationError, json.JSONDecodeError):
            sources = []
        slides.append(
            SlideModel(
                id=slide.id,
                order_index=slide.order_index,
                layout=slide.layout,  # type: ignore[arg-type]
                title=slide.title,
                elements=elements,
                notes=slide.notes,
                sources=sources,
                claim_ids=[c.id for c in slide.claims],
                is_title_slide=slide.is_title_slide,
            )
        )
    return DeckModel(
        title=presentation.title,
        subtitle=presentation.subtitle,
        language=presentation.language,  # type: ignore[arg-type]
        theme=presentation.theme,  # type: ignore[arg-type]
        professor_name=presentation.professor_name,
        university_name=presentation.university_name,
        slides=slides,
    )


def verify_presentation(db: Session, presentation: Presentation) -> list[VerificationReport]:
    slides = {s.id: s for s in presentation.slides}
    claims = [
        claim
        for slide in presentation.slides
        for claim in slide.claims
    ]
    reports: list[VerificationReport] = []
    for claim in claims:
        slides.get(claim.slide_id)
        evidence_inputs: list[verify.EvidenceInput] = []
        for link in claim.evidence:
            openable, page_number, eligible, ineligible_reason = _page_evidence_state(
                db, link.page_id, presentation.book_id
            )
            block = db.get(ContentBlock, link.block_id) if link.block_id else None
            text = block.text if block is not None else link.snippet
            if block is not None and block.book_id != presentation.book_id:
                openable = False
                eligible = False
                ineligible_reason = "The evidence block belongs to another book"
            evidence_inputs.append(
                verify.EvidenceInput(
                    block_text=text or link.snippet,
                    page_number=page_number or link.page_number or 0,
                    page_openable=openable,
                    eligible=eligible,
                    ineligible_reason=ineligible_reason,
                )
            )
        result = verify.verify_claim(claim.text, claim.origin, evidence_inputs)
        previous = db.execute(
            select(VerificationReport)
            .where(VerificationReport.claim_id == claim.id)
            .order_by(VerificationReport.created_at.desc())
            .limit(1)
        ).scalar_one_or_none()
        report = VerificationReport(
            workspace_id=presentation.workspace_id,
            presentation_id=presentation.id,
            slide_id=claim.slide_id,
            claim_id=claim.id,
            status=result.status,
            confidence=result.confidence,
            evidence_text=result.evidence_text,
            source_pages=json.dumps(result.source_pages),
            explanation=result.explanation,
            method=result.method,
            resolution=previous.resolution if previous else "",
            resolution_note=previous.resolution_note if previous else "",
            resolved_by=previous.resolved_by if previous else None,
            resolved_at=previous.resolved_at if previous else None,
            created_at=utcnow(),
        )
        db.add(report)
        reports.append(report)
    presentation.status = "needs_review" if any(r.status in verify.BLOCKING_STATUSES for r in reports) else "verified"
    db.commit()
    return reports


def verification_summary(db: Session, presentation: Presentation) -> VerificationSummary:
    reports = pres_repo.latest_reports(db, presentation.id)
    statuses = [r.status for r in reports.values() if not r.resolution]
    summary = verify.summarise(statuses)
    return VerificationSummary(**summary)


def claim_view(db: Session, presentation: Presentation, claim: SlideClaim) -> ClaimOut:
    latest = db.execute(
        select(VerificationReport)
        .where(VerificationReport.claim_id == claim.id)
        .order_by(VerificationReport.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    pages: list[int] = []
    if latest is not None:
        try:
            pages = [int(p) for p in json.loads(latest.source_pages or "[]")]
        except (json.JSONDecodeError, TypeError, ValueError):
            pages = []
    return ClaimOut(
        id=claim.id,
        slide_id=claim.slide_id,
        text=claim.text,
        origin=claim.origin,
        element_id=claim.element_id,
        status=(latest.status if latest else "needs_human_review"),
        explanation=latest.explanation if latest else "Not verified yet.",
        evidence_text=latest.evidence_text if latest else "",
        source_pages=pages,
        method=latest.method if latest else "rule_check_v1",
        checked_at=latest.created_at if latest else None,
        resolution=latest.resolution if latest else "",
        resolution_note=latest.resolution_note if latest else "",
    )


def resolve_claim(
    db: Session,
    presentation: Presentation,
    claim_id: str,
    *,
    resolution: str,
    note: str,
    new_text: str | None,
    user_id: str,
    ip: str = "",
) -> ClaimOut:
    claim = db.get(SlideClaim, claim_id)
    if claim is None or claim.slide_id not in {s.id for s in presentation.slides}:
        raise NotFound("claim")
    if new_text is not None and new_text.strip():
        claim.text = new_text.strip()[:4000]
        claim.origin = "manual_edit"
        claim.updated_at = utcnow()
    reports = verify_presentation(db, presentation)
    report = next((r for r in reports if r.claim_id == claim_id), None)
    if report is None:
        raise NotFound("verification report")
    report.resolution = resolution
    report.resolution_note = note[:1000]
    report.resolved_by = user_id
    report.resolved_at = utcnow()
    db.commit()
    from app.api.deps import audit

    audit(
        db,
        action="verification.resolve",
        user_id=user_id,
        workspace_id=presentation.workspace_id,
        target_type="claim",
        target_id=claim_id,
        meta={"resolution": resolution, "status": report.status},
        ip=ip,
    )
    return claim_view(db, presentation, claim)


def _snapshot(db: Session, presentation: Presentation, *, note: str, user_id: str | None) -> None:
    version = pres_repo.next_version_number(db, presentation.id)
    deck = deck_from_presentation(presentation)
    ordered = sorted(presentation.slides, key=lambda s: s.order_index)
    index_by_slide = {slide.id: i for i, slide in enumerate(ordered)}
    claims_payload: list[dict] = []
    for slide in ordered:
        for claim in slide.claims:
            claims_payload.append(
                {
                    "slide_index": index_by_slide[slide.id],
                    "text": claim.text,
                    "origin": claim.origin,
                    "element_id": claim.element_id,
                    "evidence": [
                        {
                            "block_id": link.block_id,
                            "page_id": link.page_id,
                            "page_number": link.page_number,
                            "snippet": link.snippet,
                        }
                        for link in claim.evidence
                    ],
                }
            )
    snapshot = json.dumps(
        {"deck": deck.model_dump(), "claims": claims_payload}, ensure_ascii=False
    )
    db.add(
        PresentationVersion(
            presentation_id=presentation.id,
            version=version,
            snapshot=snapshot,
            note=note[:200],
            created_by=user_id,
        )
    )
    db.commit()


def snapshot(db: Session, presentation: Presentation, *, note: str, user_id: str | None) -> None:
    _snapshot(db, presentation, note=note, user_id=user_id)


def update_slide(
    db: Session,
    presentation: Presentation,
    slide_id: str,
    payload: SlideUpdate,
    *,
    user_id: str,
) -> Slide:
    slide = next((s for s in presentation.slides if s.id == slide_id), None)
    if slide is None:
        raise NotFound("slide")
    if payload.title is not None:
        slide.title = payload.title
    if payload.layout is not None:
        slide.layout = payload.layout
    if payload.notes is not None:
        slide.notes = payload.notes
    if payload.elements is not None:
        _apply_elements(db, slide, payload.elements)
    slide.updated_at = utcnow()
    db.commit()
    db.refresh(presentation)
    verify_presentation(db, presentation)
    return slide


def _apply_elements(db: Session, slide: Slide, elements: list[SlideElement]) -> None:
    existing_claims = list(db.execute(select(SlideClaim).where(SlideClaim.slide_id == slide.id)).scalars())
    by_element: dict[str, list[SlideClaim]] = {}
    for claim in existing_claims:
        by_element.setdefault(claim.element_id, []).append(claim)

    remaining = {claim.id for claim in existing_claims}
    for element in elements:
        claims = sorted(by_element.get(element.id, []), key=lambda c: c.created_at)
        if element.claim_exempt:
            for claim in claims:
                remaining.discard(claim.id)
                db.delete(claim)
            continue
        if element.type in {"bullets"}:
            _sync_claim_list(db, slide, element, claims, remaining)
        elif element.type in {"text", "heading", "quote", "caption"}:
            _sync_single_claim(db, slide, element, claims, remaining)
        elif element.type == "table" and element.table is not None:
            text = " | ".join(element.table.headers) + " " + " ".join(
                " | ".join(row) for row in element.table.rows
            )
            pseudo = element.model_copy(update={"text": text})
            _sync_single_claim(db, slide, pseudo, claims, remaining)
    for claim in existing_claims:
        if claim.id in remaining:
            db.delete(claim)
    slide.elements = json.dumps([e.model_dump() for e in elements], ensure_ascii=False)


def _sync_claim_list(
    db: Session,
    slide: Slide,
    element: SlideElement,
    claims: list[SlideClaim],
    remaining: set[str],
) -> None:
    for index, item in enumerate(element.items):
        if index < len(claims):
            claim = claims[index]
            remaining.discard(claim.id)
            if claim.text != item:
                claim.text = item
                claim.origin = "manual_edit"
                claim.updated_at = utcnow()
        else:
            db.add(
                SlideClaim(
                    slide_id=slide.id,
                    text=item,
                    origin="manual_edit",
                    element_id=element.id,
                )
            )
    for extra in claims[len(element.items):]:
        remaining.discard(extra.id)
        db.delete(extra)


def _sync_single_claim(
    db: Session,
    slide: Slide,
    element: SlideElement,
    claims: list[SlideClaim],
    remaining: set[str],
) -> None:
    text = (element.text or "").strip()
    if not text:
        return
    if claims:
        claim = claims[0]
        remaining.discard(claim.id)
        if claim.text != text:
            claim.text = text
            claim.origin = "manual_edit"
            claim.updated_at = utcnow()
    else:
        db.add(
            SlideClaim(
                slide_id=slide.id,
                text=text,
                origin="manual_edit",
                element_id=element.id,
            )
        )


def _offset_order_slots(db: Session, presentation_id: str, offset: int = 1000) -> None:
    """Move all slide order indexes out of range in one statement.

    SQLite applies executemany row-by-row, so shifting in Python can collide with the
    unique (presentation_id, order_index) constraint. A single arithmetic UPDATE cannot
    collide because every new value is offset by the same amount.
    """
    db.execute(
        update(Slide)
        .where(Slide.presentation_id == presentation_id)
        .values(order_index=Slide.order_index + offset)
    )
    db.flush()


def reorder_slides(db: Session, presentation: Presentation, slide_ids: list[str]) -> None:
    existing = {slide.id: slide for slide in presentation.slides}
    if set(slide_ids) != set(existing):
        raise ValidationFailed("slide_set_mismatch", "Reorder requires exactly all slide ids.")
    _offset_order_slots(db, presentation.id)
    for index, slide_id in enumerate(slide_ids):
        db.execute(update(Slide).where(Slide.id == slide_id).values(order_index=index))
    db.commit()
    db.expire(presentation, ["slides"])
    db.refresh(presentation)


def add_slide(db: Session, presentation: Presentation, *, after_index: int, title: str, layout: str) -> Slide:
    slides = sorted(presentation.slides, key=lambda s: s.order_index)
    insert_at = max(0, min(after_index + 1, len(slides)))
    _offset_order_slots(db, presentation.id)
    new_slide = Slide(
        presentation_id=presentation.id,
        order_index=insert_at,
        layout=layout,
        title=title,
        elements=json.dumps(
            [
                SlideElement(
                    id=f"el_{uuid.uuid4().hex[:10]}",
                    type="heading",
                    text=title,
                    x=6,
                    y=10,
                    w=88,
                    h=14,
                    claim_exempt=True,
                ).model_dump()
            ]
        ),
        sources="[]",
    )
    for position, slide in enumerate(slides):
        new_index = position if position < insert_at else position + 1
        db.execute(update(Slide).where(Slide.id == slide.id).values(order_index=new_index))
    db.add(new_slide)
    db.commit()
    db.expire(presentation, ["slides"])
    db.refresh(presentation)
    return new_slide


def delete_slide(db: Session, presentation: Presentation, slide_id: str) -> None:
    slide = next((s for s in presentation.slides if s.id == slide_id), None)
    if slide is None:
        raise NotFound("slide")
    if len(presentation.slides) <= 1:
        raise ValidationFailed("last_slide", "A presentation must keep at least one slide.")
    remaining = [s for s in sorted(presentation.slides, key=lambda s: s.order_index) if s.id != slide_id]
    db.delete(slide)
    db.flush()
    _offset_order_slots(db, presentation.id)
    for index, other in enumerate(remaining):
        db.execute(update(Slide).where(Slide.id == other.id).values(order_index=index))
    db.commit()
    db.expire(presentation, ["slides"])


def link_evidence(
    db: Session,
    presentation: Presentation,
    *,
    claim_id: str,
    block_id: str,
    user_id: str,
) -> ClaimOut:
    claim = db.get(SlideClaim, claim_id)
    if claim is None or claim.slide_id not in {s.id for s in presentation.slides}:
        raise NotFound("claim")
    block = db.get(ContentBlock, block_id)
    if block is None or block.book_id != presentation.book_id:
        raise NotFound("source block")
    db.execute(delete(EvidenceLink).where(EvidenceLink.claim_id == claim.id))
    db.add(
        EvidenceLink(
            claim_id=claim.id,
            block_id=block.id,
            page_id=block.page_id,
            page_number=block.page_number,
            snippet=block.text[:400],
        )
    )
    db.commit()
    verify_presentation(db, presentation)
    return claim_view(db, presentation, claim)


def restore_version(
    db: Session, presentation: Presentation, version_id: str, *, user_id: str
) -> Presentation:
    version = pres_repo.get_version(db, presentation.id, version_id)
    if version is None:
        raise NotFound("version")
    try:
        payload = json.loads(version.snapshot)
        deck = DeckModel.model_validate(payload["deck"] if "deck" in payload else payload)
    except (PydanticValidationError, json.JSONDecodeError, KeyError) as exc:
        raise ValidationFailed("bad_snapshot", "That version cannot be restored.") from exc

    from app.services.deck_builder import ClaimDraft

    claims_by_slide: list[list[ClaimDraft]] = [[] for _ in deck.slides]
    for raw in payload.get("claims", []):
        index = raw.get("slide_index")
        if not isinstance(index, int) or not (0 <= index < len(deck.slides)):
            continue
        evidence = raw.get("evidence") or [{}]
        primary = evidence[0] if evidence else {}
        claims_by_slide[index].append(
            ClaimDraft(
                text=raw.get("text", ""),
                origin=raw.get("origin", "manual_edit"),
                element_id=raw.get("element_id", ""),
                block_id=primary.get("block_id"),
                page_id=primary.get("page_id"),
                page_number=primary.get("page_number"),
                snippet=primary.get("snippet", ""),
            )
        )
    _persist_deck(db, presentation, deck, claims_by_slide)
    presentation.title = deck.title
    verify_presentation(db, presentation)
    _snapshot(db, presentation, note=f"Restored version {version.version}", user_id=user_id)
    db.refresh(presentation)
    return presentation


def build_pptx(db: Session, presentation: Presentation) -> tuple[bytes, str]:
    summary = verification_summary(db, presentation)
    if not summary.export_allowed:
        reports = pres_repo.latest_reports(db, presentation.id)
        blocking = [
            {
                "claim_id": r.claim_id,
                "status": r.status,
                "explanation": r.explanation,
            }
            for r in reports.values()
            if r.status in verify.BLOCKING_STATUSES and not r.resolution
        ]
        raise VerificationBlocked({"blocking_claims": blocking, "summary": summary.model_dump()})
    deck = deck_from_presentation(presentation)
    if presentation.language == "ar":
        deck.language = "ar"
    data = pptx_bytes(deck)
    return data, export_filename(presentation.title)


def build_source_pdf(db: Session, presentation: Presentation, pages: list[int]) -> bytes:
    from io import BytesIO

    from pypdf import PdfReader, PdfWriter

    if not presentation.book_id:
        raise ValidationFailed("no_book", "This presentation has no linked book.")
    book = db.get(Book, presentation.book_id)
    if book is None or book.workspace_id != presentation.workspace_id:
        raise NotFound("book")
    if book.source_kind != "pdf" or not book.storage_path:
        raise ValidationFailed(
            "no_pdf_source",
            "The original book was uploaded as photographs, so a source-page PDF cannot be produced.",
        )
    source = get_storage().absolute(book.storage_path)
    reader = PdfReader(str(source))
    writer = PdfWriter()
    valid = [p for p in pages if 1 <= p <= len(reader.pages)]
    if not valid:
        raise ValidationFailed("no_pages", "Select at least one valid page.")
    for page_number in sorted(set(valid)):
        writer.add_page(reader.pages[page_number - 1])
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()
