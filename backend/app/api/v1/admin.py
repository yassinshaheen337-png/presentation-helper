from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import audit, client_ip, require_admin
from app.core.config import get_settings
from app.database.session import get_db
from app.models import AuditLog, Book, Job, Presentation, User
from app.schemas.admin import AdminJobRow, AdminOverview, AdminUserRow, StorageStats

router = APIRouter(prefix="/admin", tags=["admin"])


def _dir_size(path: Path) -> int:
    if not path.exists():
        return 0
    total = 0
    for item in path.rglob("*"):
        if item.is_file():
            try:
                total += item.stat().st_size
            except OSError:
                continue
    return total


@router.get("/overview", response_model=AdminOverview)
def overview(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
    job_limit: int = Query(default=30, ge=1, le=100),
) -> AdminOverview:
    users = list(db.execute(select(User).order_by(User.created_at.desc())).scalars())
    counts = dict(
        db.execute(
            select(Book.created_by, func.count(Book.id)).where(Book.deleted_at.is_(None)).group_by(Book.created_by)
        ).all()
    )
    jobs = list(db.execute(select(Job).order_by(Job.created_at.desc()).limit(job_limit)).scalars())
    book_titles = {
        book_id: title
        for book_id, title in db.execute(select(Book.id, Book.title)).all()
    }
    events = list(
        db.execute(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(40)).scalars()
    )
    settings = get_settings()
    storage = StorageStats(
        originals_bytes=_dir_size(settings.bucket("originals")),
        page_images_bytes=_dir_size(settings.bucket("page_images")),
        assets_bytes=_dir_size(settings.bucket("assets")),
        exports_bytes=_dir_size(settings.bucket("exports")),
        book_count=int(db.execute(select(func.count(Book.id)).where(Book.deleted_at.is_(None))).scalar_one()),
        presentation_count=int(
            db.execute(select(func.count(Presentation.id)).where(Presentation.deleted_at.is_(None))).scalar_one()
        ),
    )
    return AdminOverview(
        users=[
            AdminUserRow(
                id=user.id,
                email=user.email,
                display_name=user.display_name,
                role=user.role,
                is_active=user.is_active,
                book_count=int(counts.get(user.id, 0)),
                created_at=user.created_at,
                last_login_at=user.last_login_at,
            )
            for user in users
        ],
        jobs=[
            AdminJobRow(
                id=job.id,
                job_type=job.job_type,
                status=job.status,
                stage=job.stage,
                progress=job.progress,
                attempts=job.attempts,
                error_code=job.error_code,
                error_message=job.error_message,
                book_title=book_titles.get(job.book_id or "", "—"),
                created_at=job.created_at,
                finished_at=job.finished_at,
            )
            for job in jobs
        ],
        storage=storage,
        audit_events=[
            {
                "id": event.id,
                "action": event.action,
                "target_type": event.target_type,
                "target_id": event.target_id,
                "created_at": event.created_at.isoformat(),
                "meta": json.loads(event.meta or "{}"),
            }
            for event in events
        ],
    )


@router.post("/jobs/{job_id}/retry")
def retry_job(
    job_id: str,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    job = db.get(Job, job_id)
    if job is None:
        from app.core.errors import NotFound

        raise NotFound("job")
    job.status = "queued"
    job.stage = "queued"
    job.attempts = 0
    job.error_code = ""
    job.error_message = ""
    job.finished_at = None
    db.commit()
    audit(db, action="admin.job_retry", user_id=admin.id, target_type="job", target_id=job.id, ip=client_ip(request))
    return {"message": "Job re-queued."}


@router.post("/users/{user_id}/toggle-active")
def toggle_user(
    user_id: str,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    from app.core.errors import Forbidden, NotFound

    target = db.get(User, user_id)
    if target is None:
        raise NotFound("user")
    if target.id == admin.id:
        raise Forbidden("You cannot disable your own account.")
    target.is_active = not target.is_active
    db.commit()
    audit(
        db,
        action="admin.user_toggle",
        user_id=admin.id,
        target_type="user",
        target_id=target.id,
        meta={"is_active": target.is_active},
        ip=client_ip(request),
    )
    return {"message": "User updated.", "is_active": target.is_active}
