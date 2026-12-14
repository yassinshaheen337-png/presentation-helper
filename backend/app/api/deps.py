from __future__ import annotations

import json
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from threading import Lock

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import Forbidden, RateLimited, Unauthorized
from app.core.security import hash_token, utcnow
from app.database.session import get_db
from app.models import AuditLog, User, Workspace
from app.models import Session as DbSession


@dataclass(slots=True)
class RequestContext:
    user: User
    workspace: Workspace


_attempts: dict[str, deque[float]] = defaultdict(deque)
_attempts_lock = Lock()


def rate_limit(key: str, *, limit: int, window_seconds: int) -> None:
    """Small in-process limiter for auth endpoints. Sufficient for a single-node MVP."""
    now = time.monotonic()
    with _attempts_lock:
        bucket = _attempts[key]
        while bucket and now - bucket[0] > window_seconds:
            bucket.popleft()
        if len(bucket) >= limit:
            raise RateLimited()
        bucket.append(now)


def reset_rate_limits() -> None:
    with _attempts_lock:
        _attempts.clear()


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    return (request.client.host if request.client else "")[:64]


def user_agent(request: Request) -> str:
    return (request.headers.get("user-agent") or "")[:255]


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    settings = get_settings()
    token = request.cookies.get(settings.session_cookie_name)
    if not token:
        raise Unauthorized()
    row = db.execute(
        select(DbSession).where(DbSession.token_hash == hash_token(token))
    ).scalar_one_or_none()
    if row is None:
        raise Unauthorized()
    if row.expires_at <= utcnow():
        db.delete(row)
        db.commit()
        raise Unauthorized("Your session has expired. Please sign in again.")
    user = db.get(User, row.user_id)
    if user is None or not user.is_active:
        raise Unauthorized()
    return user


def get_optional_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    try:
        return get_current_user(request, db)
    except Unauthorized:
        return None


def get_current_workspace(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> Workspace:
    workspace = db.execute(
        select(Workspace).where(
            Workspace.owner_user_id == user.id, Workspace.deleted_at.is_(None)
        )
    ).scalar_one_or_none()
    if workspace is None:
        raise Forbidden("No workspace is available for this account.")
    return workspace


def get_context(
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
) -> RequestContext:
    return RequestContext(user=user, workspace=workspace)


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role not in {"owner", "admin"}:
        raise Forbidden("Administrator access is required.")
    return user


def audit(
    db: Session,
    *,
    action: str,
    user_id: str | None = None,
    workspace_id: str | None = None,
    target_type: str = "",
    target_id: str = "",
    meta: dict | None = None,
    ip: str = "",
    commit: bool = True,
) -> None:
    db.add(
        AuditLog(
            action=action,
            user_id=user_id,
            workspace_id=workspace_id,
            target_type=target_type,
            target_id=target_id,
            meta=json.dumps(meta or {}, ensure_ascii=False)[:4000],
            ip=ip,
        )
    )
    if commit:
        db.commit()
