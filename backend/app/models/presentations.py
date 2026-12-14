from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, new_id


class Presentation(Base, TimestampMixin):
    __tablename__ = "presentations"
    __table_args__ = (Index("ix_presentations_workspace_created", "workspace_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    book_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("books.id", ondelete="SET NULL"), nullable=True
    )

    title: Mapped[str] = mapped_column(String(400), nullable=False)
    subtitle: Mapped[str] = mapped_column(String(400), default="", nullable=False)
    language: Mapped[str] = mapped_column(String(5), default="ar", nullable=False)
    academic_level: Mapped[str] = mapped_column(String(40), default="undergraduate", nullable=False)
    theme: Mapped[str] = mapped_column(String(40), default="academic_classic", nullable=False)
    config: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    professor_name: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    university_name: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    logo_path: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    generation_mode: Mapped[str] = mapped_column(String(20), default="deterministic", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="draft", nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    slides: Mapped[list[Slide]] = relationship(
        back_populates="presentation", cascade="all, delete-orphan", order_by="Slide.order_index"
    )


class Slide(Base, TimestampMixin):
    __tablename__ = "slides"
    __table_args__ = (UniqueConstraint("presentation_id", "order_index", name="slide_order"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    presentation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("presentations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    order_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    layout: Mapped[str] = mapped_column(String(40), default="title_content", nullable=False)
    title: Mapped[str] = mapped_column(String(400), default="", nullable=False)
    elements: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    sources: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_title_slide: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    presentation: Mapped[Presentation] = relationship(back_populates="slides")
    claims: Mapped[list[SlideClaim]] = relationship(
        back_populates="slide", cascade="all, delete-orphan"
    )


class SlideClaim(Base):
    __tablename__ = "slide_claims"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    slide_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("slides.id", ondelete="CASCADE"), nullable=False, index=True
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    origin: Mapped[str] = mapped_column(String(24), default="source_extract", nullable=False)
    element_id: Mapped[str] = mapped_column(String(60), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    slide: Mapped[Slide] = relationship(back_populates="claims")
    evidence: Mapped[list[EvidenceLink]] = relationship(
        back_populates="claim", cascade="all, delete-orphan"
    )


class EvidenceLink(Base):
    __tablename__ = "evidence_links"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    claim_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("slide_claims.id", ondelete="CASCADE"), nullable=False, index=True
    )
    block_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("content_blocks.id", ondelete="SET NULL"), nullable=True
    )
    page_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("book_pages.id", ondelete="SET NULL"), nullable=True
    )
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    snippet: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    claim: Mapped[SlideClaim] = relationship(back_populates="evidence")


class VerificationReport(Base):
    __tablename__ = "verification_reports"
    __table_args__ = (
        Index("ix_verification_presentation", "presentation_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    presentation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("presentations.id", ondelete="CASCADE"), nullable=False
    )
    slide_id: Mapped[str] = mapped_column(String(36), nullable=False)
    claim_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("slide_claims.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(28), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    evidence_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    source_pages: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    explanation: Mapped[str] = mapped_column(Text, default="", nullable=False)
    method: Mapped[str] = mapped_column(String(60), default="rule_check_v1", nullable=False)
    resolution: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    resolution_note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    resolved_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)


class PresentationVersion(Base):
    __tablename__ = "presentation_versions"
    __table_args__ = (
        UniqueConstraint("presentation_id", "version", name="presentation_version_number"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    presentation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("presentations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot: Mapped[str] = mapped_column(Text, nullable=False)
    note: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (Index("ix_jobs_status_created", "status", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    workspace_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    book_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("books.id", ondelete="CASCADE"), nullable=True
    )
    job_type: Mapped[str] = mapped_column(String(40), default="book_ingest", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="queued", nullable=False)
    stage: Mapped[str] = mapped_column(String(40), default="queued", nullable=False)
    progress: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    payload: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    result: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    error_code: Mapped[str] = mapped_column(String(60), default="", nullable=False)
    error_message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
