from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import NotFound
from app.models import (
    Presentation,
    PresentationVersion,
    Slide,
    SlideClaim,
    VerificationReport,
)


def list_presentations(
    db: Session, workspace_id: str, *, limit: int = 50, offset: int = 0
) -> tuple[list[Presentation], int]:
    stmt = (
        select(Presentation)
        .where(Presentation.workspace_id == workspace_id, Presentation.deleted_at.is_(None))
        .options(selectinload(Presentation.slides))
    )
    total = db.execute(
        select(func.count()).select_from(
            select(Presentation.id)
            .where(Presentation.workspace_id == workspace_id, Presentation.deleted_at.is_(None))
            .subquery()
        )
    ).scalar_one()
    items = list(db.execute(stmt.order_by(Presentation.created_at.desc()).limit(limit).offset(offset)).scalars())
    return items, int(total)


def get_presentation(
    db: Session, workspace_id: str, presentation_id: str, *, with_slides: bool = True
) -> Presentation:
    stmt = select(Presentation).where(
        Presentation.workspace_id == workspace_id,
        Presentation.id == presentation_id,
        Presentation.deleted_at.is_(None),
    )
    if with_slides:
        stmt = stmt.options(
            selectinload(Presentation.slides).selectinload(Slide.claims).selectinload(SlideClaim.evidence)
        )
    presentation = db.execute(stmt).scalar_one_or_none()
    if presentation is None:
        raise NotFound("presentation")
    return presentation


def latest_reports(db: Session, presentation_id: str) -> dict[str, VerificationReport]:
    """Latest report per claim (reports are append-only)."""
    rows = db.execute(
        select(VerificationReport)
        .where(VerificationReport.presentation_id == presentation_id)
        .order_by(VerificationReport.created_at.asc())
    ).scalars()
    latest: dict[str, VerificationReport] = {}
    for row in rows:
        latest[row.claim_id] = row
    return latest


def next_version_number(db: Session, presentation_id: str) -> int:
    current = db.execute(
        select(func.max(PresentationVersion.version)).where(
            PresentationVersion.presentation_id == presentation_id
        )
    ).scalar()
    return int(current or 0) + 1


def list_versions(db: Session, presentation_id: str) -> list[PresentationVersion]:
    return list(
        db.execute(
            select(PresentationVersion)
            .where(PresentationVersion.presentation_id == presentation_id)
            .order_by(PresentationVersion.version.desc())
        ).scalars()
    )


def get_version(db: Session, presentation_id: str, version_id: str) -> PresentationVersion | None:
    return db.execute(
        select(PresentationVersion).where(
            PresentationVersion.presentation_id == presentation_id,
            PresentationVersion.id == version_id,
        )
    ).scalar_one_or_none()
