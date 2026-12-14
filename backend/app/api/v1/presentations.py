from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import RequestContext, audit, client_ip, get_context
from app.core.errors import NotFound, ValidationFailed
from app.core.security import utcnow
from app.database.session import get_db
from app.integrations.ai.registry import ai_registry
from app.models import Presentation, SlideClaim
from app.repositories import presentations as pres_repo
from app.schemas.presentations import (
    ChatEditPreview,
    ChatEditRequest,
    ClaimOut,
    PresentationConfig,
    PresentationDetail,
    PresentationOut,
    ReorderRequest,
    ResolveClaimRequest,
    SlideCreate,
    SlideModel,
    SlideUpdate,
    ThemeUpdate,
    VerificationReportOut,
    VersionOut,
)
from app.services import chat_edit
from app.services import presentation_service as pres_service

router = APIRouter(prefix="/presentations", tags=["presentations"])


def _presentation_out(db: Session, presentation: Presentation) -> PresentationOut:
    summary = pres_service.verification_summary(db, presentation)
    return PresentationOut(
        id=presentation.id,
        title=presentation.title,
        subtitle=presentation.subtitle,
        language=presentation.language,
        academic_level=presentation.academic_level,
        theme=presentation.theme,
        professor_name=presentation.professor_name,
        university_name=presentation.university_name,
        generation_mode=presentation.generation_mode,
        status=presentation.status,
        book_id=presentation.book_id,
        slide_count=len(presentation.slides),
        created_at=presentation.created_at,
        updated_at=presentation.updated_at,
        verification_summary=summary,
    )


@router.post("", response_model=PresentationOut, status_code=201)
def create_presentation(
    config: PresentationConfig,
    request: Request,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
) -> PresentationOut:
    presentation = pres_service.create_presentation(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        config=config,
        ai_provider=ai_registry().get(),
    )
    audit(
        db,
        action="presentation.create",
        user_id=ctx.user.id,
        workspace_id=ctx.workspace.id,
        target_type="presentation",
        target_id=presentation.id,
        meta={"lessons": len(config.lesson_ids), "slides": len(presentation.slides)},
        ip=client_ip(request),
    )
    return _presentation_out(db, presentation)


@router.get("", response_model=list[PresentationOut])
def list_presentations(
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[PresentationOut]:
    items, _ = pres_repo.list_presentations(db, ctx.workspace.id, limit=limit, offset=offset)
    return [_presentation_out(db, item) for item in items]


@router.get("/{presentation_id}", response_model=PresentationDetail)
def get_presentation(
    presentation_id: str,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
) -> PresentationDetail:
    presentation = pres_repo.get_presentation(db, ctx.workspace.id, presentation_id)
    deck = pres_service.deck_from_presentation(presentation)
    base = _presentation_out(db, presentation)
    try:
        config = json.loads(presentation.config or "{}")
    except json.JSONDecodeError:
        config = {}
    return PresentationDetail(
        **base.model_dump(),
        slides=deck.slides,
        config=config,
    )


@router.delete("/{presentation_id}")
def delete_presentation(
    presentation_id: str,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
) -> dict:
    presentation = pres_repo.get_presentation(db, ctx.workspace.id, presentation_id, with_slides=False)
    presentation.deleted_at = utcnow()
    db.commit()
    return {"message": "Presentation moved to trash."}


@router.patch("/{presentation_id}/theme", response_model=PresentationOut)
def update_theme(
    presentation_id: str,
    payload: ThemeUpdate,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
) -> PresentationOut:
    presentation = pres_repo.get_presentation(db, ctx.workspace.id, presentation_id)
    presentation.theme = payload.theme
    db.commit()
    db.refresh(presentation)
    return _presentation_out(db, presentation)


@router.get("/{presentation_id}/verification", response_model=VerificationReportOut)
def verification_report(
    presentation_id: str,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
) -> VerificationReportOut:
    presentation = pres_repo.get_presentation(db, ctx.workspace.id, presentation_id)
    summary = pres_service.verification_summary(db, presentation)
    claims = [
        pres_service.claim_view(db, presentation, claim)
        for slide in sorted(presentation.slides, key=lambda s: s.order_index)
        for claim in slide.claims
    ]
    from app.models import Book

    book = db.get(Book, presentation.book_id) if presentation.book_id else None
    return VerificationReportOut(
        presentation_id=presentation.id,
        summary=summary,
        claims=claims,
        generated_at=utcnow(),
        book_title=book.title if book else "",
    )


def _find_claim(db: Session, presentation: Presentation, claim_id: str) -> SlideClaim:
    for slide in presentation.slides:
        for claim in slide.claims:
            if claim.id == claim_id:
                return claim
    raise NotFound("claim")


@router.post("/{presentation_id}/claims/{claim_id}/resolve", response_model=ClaimOut)
def resolve_claim(
    presentation_id: str,
    claim_id: str,
    payload: ResolveClaimRequest,
    request: Request,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
) -> ClaimOut:
    presentation = pres_repo.get_presentation(db, ctx.workspace.id, presentation_id)
    return pres_service.resolve_claim(
        db,
        presentation,
        claim_id,
        resolution=payload.resolution,
        note=payload.note,
        new_text=payload.new_text,
        user_id=ctx.user.id,
        ip=client_ip(request),
    )


@router.post("/{presentation_id}/claims/{claim_id}/evidence", response_model=ClaimOut)
def link_claim_evidence(
    presentation_id: str,
    claim_id: str,
    payload: dict,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
) -> ClaimOut:
    block_id = str(payload.get("block_id", "")).strip()
    if not block_id:
        raise ValidationFailed("missing_block", "A source block id is required.")
    presentation = pres_repo.get_presentation(db, ctx.workspace.id, presentation_id)
    return pres_service.link_evidence(
        db, presentation, claim_id=claim_id, block_id=block_id, user_id=ctx.user.id
    )


@router.patch("/{presentation_id}/slides/{slide_id}", response_model=PresentationDetail)
def update_slide(
    presentation_id: str,
    slide_id: str,
    payload: SlideUpdate,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
) -> PresentationDetail:
    presentation = pres_repo.get_presentation(db, ctx.workspace.id, presentation_id)
    pres_service.update_slide(db, presentation, slide_id, payload, user_id=ctx.user.id)
    db.expire(presentation, ["slides"])
    db.refresh(presentation)
    pres_service.snapshot(
        db, presentation, note="Visual edit", user_id=ctx.user.id
    )
    deck = pres_service.deck_from_presentation(presentation)
    base = _presentation_out(db, presentation)
    return PresentationDetail(**base.model_dump(), slides=deck.slides, config={})


@router.post("/{presentation_id}/slides", response_model=PresentationDetail)
def add_slide(
    presentation_id: str,
    payload: SlideCreate,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
) -> PresentationDetail:
    presentation = pres_repo.get_presentation(db, ctx.workspace.id, presentation_id)
    pres_service.add_slide(
        db,
        presentation,
        after_index=payload.after_index,
        title=payload.title,
        layout=payload.layout,
    )
    db.expire(presentation, ["slides"])
    db.refresh(presentation)
    pres_service.verify_presentation(db, presentation)
    pres_service.snapshot(db, presentation, note="Slide added", user_id=ctx.user.id)
    deck = pres_service.deck_from_presentation(presentation)
    base = _presentation_out(db, presentation)
    return PresentationDetail(**base.model_dump(), slides=deck.slides, config={})


@router.delete("/{presentation_id}/slides/{slide_id}", response_model=PresentationDetail)
def delete_slide(
    presentation_id: str,
    slide_id: str,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
) -> PresentationDetail:
    presentation = pres_repo.get_presentation(db, ctx.workspace.id, presentation_id)
    pres_service.delete_slide(db, presentation, slide_id)
    db.expire(presentation, ["slides"])
    db.refresh(presentation)
    pres_service.verify_presentation(db, presentation)
    pres_service.snapshot(db, presentation, note="Slide deleted", user_id=ctx.user.id)
    deck = pres_service.deck_from_presentation(presentation)
    base = _presentation_out(db, presentation)
    return PresentationDetail(**base.model_dump(), slides=deck.slides, config={})


@router.post("/{presentation_id}/reorder", response_model=PresentationDetail)
def reorder_slides(
    presentation_id: str,
    payload: ReorderRequest,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
) -> PresentationDetail:
    presentation = pres_repo.get_presentation(db, ctx.workspace.id, presentation_id)
    pres_service.reorder_slides(db, presentation, payload.slide_ids)
    db.expire(presentation, ["slides"])
    db.refresh(presentation)
    pres_service.snapshot(db, presentation, note="Slides reordered", user_id=ctx.user.id)
    deck = pres_service.deck_from_presentation(presentation)
    base = _presentation_out(db, presentation)
    return PresentationDetail(**base.model_dump(), slides=deck.slides, config={})


@router.get("/{presentation_id}/versions", response_model=list[VersionOut])
def list_versions(
    presentation_id: str,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
) -> list[VersionOut]:
    presentation = pres_repo.get_presentation(db, ctx.workspace.id, presentation_id, with_slides=False)
    return [
        VersionOut(id=v.id, version=v.version, note=v.note, created_at=v.created_at)
        for v in pres_repo.list_versions(db, presentation.id)
    ]


@router.post("/{presentation_id}/versions/{version_id}/restore", response_model=PresentationDetail)
def restore_version(
    presentation_id: str,
    version_id: str,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
) -> PresentationDetail:
    presentation = pres_repo.get_presentation(db, ctx.workspace.id, presentation_id)
    pres_service.restore_version(db, presentation, version_id, user_id=ctx.user.id)
    db.expire(presentation, ["slides"])
    db.refresh(presentation)
    deck = pres_service.deck_from_presentation(presentation)
    base = _presentation_out(db, presentation)
    return PresentationDetail(**base.model_dump(), slides=deck.slides, config={})


@router.post("/{presentation_id}/chat/preview", response_model=ChatEditPreview)
def chat_preview(
    presentation_id: str,
    payload: ChatEditRequest,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
) -> ChatEditPreview:
    presentation = pres_repo.get_presentation(db, ctx.workspace.id, presentation_id)
    return chat_edit.preview_chat_edit(
        db, presentation, payload.instruction, payload.slide_id, ai_registry().get()
    )


@router.post("/{presentation_id}/chat/apply", response_model=PresentationDetail)
def chat_apply(
    presentation_id: str,
    payload: dict,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
) -> PresentationDetail:
    raw_slides = payload.get("slides")
    instruction = str(payload.get("instruction", ""))[:2000]
    if not isinstance(raw_slides, list):
        raise ValidationFailed("missing_slides", "The preview payload is missing slides.")
    try:
        slides = [SlideModel.model_validate(item) for item in raw_slides]
    except Exception as exc:  # noqa: BLE001
        raise ValidationFailed("invalid_slides", "The preview payload is invalid.") from exc
    presentation = pres_repo.get_presentation(db, ctx.workspace.id, presentation_id)
    chat_edit.apply_chat_edit(db, presentation, slides, instruction=instruction, user_id=ctx.user.id)
    db.expire(presentation, ["slides"])
    db.refresh(presentation)
    deck = pres_service.deck_from_presentation(presentation)
    base = _presentation_out(db, presentation)
    return PresentationDetail(**base.model_dump(), slides=deck.slides, config={})


@router.get("/{presentation_id}/export/pptx")
def export_pptx(
    presentation_id: str,
    request: Request,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
) -> Response:
    presentation = pres_repo.get_presentation(db, ctx.workspace.id, presentation_id)
    data, filename = pres_service.build_pptx(db, presentation)
    audit(
        db,
        action="presentation.export_pptx",
        user_id=ctx.user.id,
        workspace_id=ctx.workspace.id,
        target_type="presentation",
        target_id=presentation.id,
        meta={"bytes": len(data), "filename": filename},
        ip=client_ip(request),
    )
    from urllib.parse import quote

    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}",
            "Cache-Control": "no-store",
        },
    )


@router.get("/{presentation_id}/export/source-pdf")
def export_source_pdf(
    presentation_id: str,
    request: Request,
    ctx: RequestContext = Depends(get_context),
    db: Session = Depends(get_db),
    pages: str = Query(default="", max_length=400),
) -> Response:
    presentation = pres_repo.get_presentation(db, ctx.workspace.id, presentation_id)
    requested: list[int] = []
    for part in pages.split(","):
        part = part.strip()
        if part.isdigit():
            requested.append(int(part))
    if not requested:
        deck = pres_service.deck_from_presentation(presentation)
        requested = sorted({src.page_number for slide in deck.slides for src in slide.sources})
    data = pres_service.build_source_pdf(db, presentation, requested)
    audit(
        db,
        action="presentation.export_source_pdf",
        user_id=ctx.user.id,
        workspace_id=ctx.workspace.id,
        target_type="presentation",
        target_id=presentation.id,
        meta={"pages": requested},
        ip=client_ip(request),
    )
    filename = f"source-pages-{presentation.id[:8]}.pdf"
    return Response(
        content=data,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
