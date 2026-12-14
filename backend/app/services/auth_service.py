from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError, Unauthorized, ValidationFailed
from app.core.security import (
    hash_password,
    hash_token,
    new_session_token,
    password_problem,
    session_expiry,
    utcnow,
    verify_password,
)
from app.models import Profile, User, Workspace, WorkspaceMember
from app.models import Session as DbSession

ADMIN_ROLES = {"owner", "admin"}


def normalize_email(email: str) -> str:
    return email.strip().lower()


def get_user_by_email(db: Session, email: str) -> User | None:
    return db.execute(
        select(User).where(User.email == normalize_email(email))
    ).scalar_one_or_none()


def create_user(
    db: Session,
    *,
    email: str,
    display_name: str,
    password: str | None,
    google_sub: str | None = None,
    locale: str = "ar",
) -> User:
    email = normalize_email(email)
    if "@" not in email or len(email) > 320:
        raise ValidationFailed("invalid_email", "Please provide a valid email address.")
    display_name = (display_name or "").strip()[:120] or email.split("@")[0]
    if password is not None:
        problem = password_problem(password)
        if problem:
            raise ValidationFailed("weak_password", problem)
        pw_hash: str | None = hash_password(password)
    else:
        pw_hash = None
    if get_user_by_email(db, email) is not None:
        raise AppError("email_taken", "An account with this email already exists.", status_code=409)

    settings = get_settings()
    is_admin = bool(settings.admin_email) and email == normalize_email(settings.admin_email)
    user = User(
        email=email,
        display_name=display_name,
        password_hash=pw_hash,
        google_sub=google_sub,
        role="owner" if is_admin else "user",
    )
    db.add(user)
    db.flush()
    workspace = Workspace(owner_user_id=user.id, name=f"{display_name}'s Workspace")
    db.add(workspace)
    db.flush()
    db.add(WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="owner"))
    db.add(Profile(user_id=user.id, preferred_language=locale if locale in {"ar", "en"} else "ar"))
    db.commit()
    db.refresh(user)
    return user


def authenticate(db: Session, email: str, password: str) -> User:
    user = get_user_by_email(db, email)
    if user is None or not user.password_hash or not verify_password(password, user.password_hash):
        raise Unauthorized("Incorrect email or password.")
    if not user.is_active:
        raise Unauthorized("This account is disabled.")
    return user


def start_session(
    db: Session, user: User, *, ip: str = "", agent: str = ""
) -> tuple[str, datetime]:
    token = new_session_token()
    expires = session_expiry()
    db.add(
        DbSession(
            token_hash=hash_token(token),
            user_id=user.id,
            expires_at=expires,
            ip=ip,
            user_agent=agent,
            created_at=utcnow(),
        )
    )
    user.last_login_at = utcnow()
    db.commit()
    return token, expires


def end_session(db: Session, token: str | None) -> None:
    if not token:
        return
    row = db.execute(
        select(DbSession).where(DbSession.token_hash == hash_token(token))
    ).scalar_one_or_none()
    if row is not None:
        db.delete(row)
        db.commit()


def end_all_sessions(db: Session, user_id: str) -> None:
    for row in db.execute(select(DbSession).where(DbSession.user_id == user_id)).scalars():
        db.delete(row)
    db.commit()


def upsert_google_user(db: Session, *, sub: str, email: str, name: str) -> User:
    user = db.execute(select(User).where(User.google_sub == sub)).scalar_one_or_none()
    if user is not None:
        return user
    existing = get_user_by_email(db, email)
    if existing is not None:
        existing.google_sub = sub
        db.commit()
        return existing
    return create_user(db, email=email, display_name=name, password=None, google_sub=sub)
