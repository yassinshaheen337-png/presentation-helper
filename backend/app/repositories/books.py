from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import NotFound
from app.integrations.documents.text_processing import ARABIC_RE, search_normalize
from app.models import Book, BookPage, Chapter, ContentBlock, Job, Lesson

_ARABIC_FOLDS = (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ٱ", "ا"), ("ى", "ي"))


def _fold_arabic(text: str) -> str:
    """Fold common Arabic letter variants so normalized search matches them."""
    for source, target in _ARABIC_FOLDS:
        text = text.replace(source, target)
    return text


def _books_query(workspace_id: str) -> Select[tuple[Book]]:
    return select(Book).where(Book.workspace_id == workspace_id, Book.deleted_at.is_(None))


def list_books(
    db: Session,
    workspace_id: str,
    *,
    query: str = "",
    status: str | None = None,
    include_archived: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Book], int]:
    stmt = _books_query(workspace_id)
    if query.strip():
        needle = f"%{query.strip()}%"
        stmt = stmt.where(
            or_(
                Book.title.ilike(needle),
                Book.author.ilike(needle),
                Book.subject.ilike(needle),
            )
        )
    if status:
        stmt = stmt.where(Book.status == status)
    if not include_archived:
        stmt = stmt.where(Book.archived_at.is_(None))
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    items = list(
        db.execute(stmt.order_by(Book.created_at.desc()).limit(limit).offset(offset)).scalars()
    )
    return items, int(total)


def get_book(db: Session, workspace_id: str, book_id: str, *, include_deleted: bool = False) -> Book:
    stmt = select(Book).where(Book.workspace_id == workspace_id, Book.id == book_id)
    if not include_deleted:
        stmt = stmt.where(Book.deleted_at.is_(None))
    book = db.execute(stmt).scalar_one_or_none()
    if book is None:
        # 404 (not 403) so foreign IDs cannot be used to probe existence.
        raise NotFound("book")
    return book


def get_page(db: Session, book: Book, page_number: int) -> BookPage | None:
    return db.execute(
        select(BookPage).where(
            BookPage.book_id == book.id, BookPage.page_number == page_number
        )
    ).scalar_one_or_none()


def list_pages(db: Session, book_id: str) -> list[BookPage]:
    return list(
        db.execute(
            select(BookPage).where(BookPage.book_id == book_id).order_by(BookPage.page_number)
        ).scalars()
    )


def list_chapters(db: Session, book_id: str) -> list[Chapter]:
    return list(
        db.execute(
            select(Chapter)
            .where(Chapter.book_id == book_id)
            .options(selectinload(Chapter.lessons))
            .order_by(Chapter.order_index)
        ).scalars()
    )


def list_lessons(db: Session, workspace_id: str, book_id: str) -> list[Lesson]:
    return list(
        db.execute(
            select(Lesson)
            .join(Chapter, Lesson.chapter_id == Chapter.id)
            .where(Chapter.book_id == book_id, Lesson.book_id == book_id)
            .order_by(Chapter.order_index, Lesson.order_index)
        ).scalars()
    )


def get_lessons_by_ids(
    db: Session, workspace_id: str, book_id: str, lesson_ids: list[str]
) -> list[Lesson]:
    if not lesson_ids:
        return []
    rows = list(
        db.execute(
            select(Lesson).where(
                Lesson.book_id == book_id, Lesson.id.in_(lesson_ids), Lesson.chapter_id.is_not(None)
            )
        ).scalars()
    )
    by_id = {row.id: row for row in rows}
    return [by_id[i] for i in lesson_ids if i in by_id]


def blocks_for_pages(
    db: Session, book_id: str, start_page: int, end_page: int, *, limit: int = 400
) -> list[ContentBlock]:
    return list(
        db.execute(
            select(ContentBlock)
            .where(
                ContentBlock.book_id == book_id,
                ContentBlock.page_number >= start_page,
                ContentBlock.page_number <= end_page,
            )
            .order_by(ContentBlock.page_number, ContentBlock.order_index)
            .limit(limit)
        ).scalars()
    )


def blocks_for_page(db: Session, page_id: str) -> list[ContentBlock]:
    return list(
        db.execute(
            select(ContentBlock)
            .where(ContentBlock.page_id == page_id)
            .order_by(ContentBlock.order_index)
        ).scalars()
    )


def get_blocks_by_ids(db: Session, workspace_id: str, block_ids: list[str]) -> dict[str, ContentBlock]:
    if not block_ids:
        return {}
    rows = db.execute(
        select(ContentBlock).where(
            ContentBlock.workspace_id == workspace_id, ContentBlock.id.in_(block_ids)
        )
    ).scalars()
    return {row.id: row for row in rows}


@dataclass(slots=True)
class BookSearchHit:
    block_id: str
    page_number: int
    snippet: str
    block_type: str


def search_blocks(
    db: Session, workspace_id: str, book_id: str, query: str, *, limit: int = 60
) -> list[BookSearchHit]:
    needle = query.strip()
    if len(needle) < 2:
        return []
    # Search uses the lossy normalized column, never the evidence text. This keeps
    # "H2O" findable for "H₂O" without rewriting the stored evidence.
    search_value = search_normalize(needle)
    if not search_value:
        return []
    text_column = func.coalesce(func.nullif(ContentBlock.search_text, ""), ContentBlock.text)
    if ARABIC_RE.search(needle):
        # Old rows may not have search_text yet; fold the fallback text column too.
        for source, target in _ARABIC_FOLDS:
            text_column = func.replace(text_column, source, target)
    rows = db.execute(
        select(ContentBlock)
        .where(
            ContentBlock.workspace_id == workspace_id,
            ContentBlock.book_id == book_id,
            text_column.ilike(f"%{search_value}%"),
        )
        .order_by(ContentBlock.page_number, ContentBlock.order_index)
        .limit(limit)
    ).scalars()
    hits: list[BookSearchHit] = []
    for block in rows:
        pos = search_normalize(block.text).find(search_value)
        start = max(0, pos - 60) if pos >= 0 else 0
        snippet = block.text[start : start + 220].replace("\n", " ").strip()
        if start > 0:
            snippet = "… " + snippet
        hits.append(
            BookSearchHit(
                block_id=block.id,
                page_number=block.page_number,
                snippet=snippet,
                block_type=block.block_type,
            )
        )
    return hits


def latest_job(db: Session, book_id: str) -> Job | None:
    return db.execute(
        select(Job).where(Job.book_id == book_id).order_by(Job.created_at.desc()).limit(1)
    ).scalar_one_or_none()


def jobs_for_book(db: Session, book_id: str, *, limit: int = 10) -> list[Job]:
    return list(
        db.execute(
            select(Job).where(Job.book_id == book_id).order_by(Job.created_at.desc()).limit(limit)
        ).scalars()
    )


def pages_needing_review(db: Session, book_id: str) -> list[int]:
    return list(
        db.execute(
            select(BookPage.page_number)
            .where(BookPage.book_id == book_id, BookPage.needs_review.is_(True))
            .order_by(BookPage.page_number)
        ).scalars()
    )


def count_books(db: Session, workspace_id: str) -> int:
    return int(
        db.execute(
            select(func.count()).select_from(Book).where(
                Book.workspace_id == workspace_id, Book.deleted_at.is_(None)
            )
        ).scalar_one()
    )
