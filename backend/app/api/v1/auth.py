from __future__ import annotations

import secrets
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import (
    audit,
    client_ip,
    get_current_user,
    rate_limit,
    require_admin,
    user_agent,
)
from app.core.config import get_settings
from app.core.errors import AppError, Forbidden, Unauthorized, ValidationFailed
from app.core.security import hash_password, verify_password
from app.database.session import get_db
from app.integrations.ai.registry import ai_registry
from app.integrations.ocr.provider import ocr_available
from app.models import Profile, User, Workspace
from app.schemas.auth import (
    AuthStatus,
    LoginRequest,
    PasswordChange,
    ProfileOut,
    ProfileUpdate,
    RegisterRequest,
    UserOut,
)
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"


def _set_session_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.secure_cookies,
        max_age=settings.session_ttl_hours * 3600,
        path="/",
    )


def _user_out(db: Session, user: User) -> UserOut:
    workspace = db.execute(
        select(Workspace).where(Workspace.owner_user_id == user.id, Workspace.deleted_at.is_(None))
    ).scalar_one_or_none()
    profile = db.execute(select(Profile).where(Profile.user_id == user.id)).scalar_one_or_none()
    return UserOut(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        role=user.role,
        is_active=user.is_active,
        profile=ProfileOut(
            academic_title=profile.academic_title if profile else "",
            institution=profile.institution if profile else "",
            department=profile.department if profile else "",
            preferred_language=profile.preferred_language if profile else "ar",
            bio=profile.bio if profile else "",
        ),
        workspace_id=workspace.id if workspace else "",
        workspace_name=workspace.name if workspace else "",
    )


@router.get("/status", response_model=AuthStatus)
def auth_status(request: Request, db: Session = Depends(get_db)) -> AuthStatus:
    from app.api.deps import get_optional_user

    user = get_optional_user(request, db)
    settings = get_settings()
    return AuthStatus(
        authenticated=user is not None,
        user=_user_out(db, user) if user else None,
        google_oauth_enabled=settings.google_oauth_enabled,
        registration_enabled=settings.allow_registration,
        ai_provider=ai_registry().info()["provider"],
        ocr_available=ocr_available(),
    )


@router.post("/register", response_model=UserOut, status_code=201)
def register(payload: RegisterRequest, request: Request, response: Response, db: Session = Depends(get_db)) -> UserOut:
    settings = get_settings()
    if not settings.allow_registration:
        raise Forbidden("Registration is closed on this installation.")
    rate_limit(f"register:{client_ip(request)}", limit=8, window_seconds=3600)
    user = auth_service.create_user(
        db,
        email=str(payload.email),
        display_name=payload.display_name,
        password=payload.password,
        locale=payload.locale,
    )
    token, _ = auth_service.start_session(db, user, ip=client_ip(request), agent=user_agent(request))
    _set_session_cookie(response, token)
    audit(db, action="auth.register", user_id=user.id, ip=client_ip(request), target_type="user", target_id=user.id)
    return _user_out(db, user)


@router.post("/login", response_model=UserOut)
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)) -> UserOut:
    rate_limit(f"login:{client_ip(request)}", limit=10, window_seconds=900)
    user = auth_service.authenticate(db, str(payload.email), payload.password)
    token, _ = auth_service.start_session(db, user, ip=client_ip(request), agent=user_agent(request))
    _set_session_cookie(response, token)
    audit(db, action="auth.login", user_id=user.id, ip=client_ip(request), target_type="user", target_id=user.id)
    return _user_out(db, user)


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)) -> dict:
    settings = get_settings()
    token = request.cookies.get(settings.session_cookie_name)
    auth_service.end_session(db, token)
    response.delete_cookie(settings.session_cookie_name, path="/")
    return {"message": "Signed out."}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> UserOut:
    return _user_out(db, user)


@router.patch("/profile", response_model=UserOut)
def update_profile(
    payload: ProfileUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserOut:
    profile = db.execute(select(Profile).where(Profile.user_id == user.id)).scalar_one_or_none()
    if profile is None:
        profile = Profile(user_id=user.id)
        db.add(profile)
    profile.academic_title = payload.academic_title.strip()[:120]
    profile.institution = payload.institution.strip()[:200]
    profile.department = payload.department.strip()[:200]
    profile.preferred_language = payload.preferred_language
    profile.bio = payload.bio.strip()[:2000]
    db.commit()
    db.refresh(user)
    return _user_out(db, user)


@router.patch("/display-name", response_model=UserOut)
def update_display_name(
    payload: dict,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserOut:
    name = str(payload.get("display_name", "")).strip()
    if not (1 <= len(name) <= 120):
        raise ValidationFailed("invalid_name", "Display name must be 1-120 characters.")
    user.display_name = name
    db.commit()
    db.refresh(user)
    return _user_out(db, user)


@router.post("/password")
def change_password(
    payload: PasswordChange,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if not user.password_hash or not verify_password(payload.current_password, user.password_hash):
        raise Unauthorized("Current password is incorrect.")
    from app.core.security import password_problem

    problem = password_problem(payload.new_password)
    if problem:
        raise ValidationFailed("weak_password", problem)
    user.password_hash = hash_password(payload.new_password)
    db.commit()
    auth_service.end_all_sessions(db, user.id)
    audit(db, action="auth.password_changed", user_id=user.id, ip=client_ip(request))
    return {"message": "Password updated. Please sign in again."}


@router.get("/google/login")
def google_login(request: Request) -> RedirectResponse:
    settings = get_settings()
    if not settings.google_oauth_enabled:
        raise AppError(
            "google_disabled",
            "Google sign-in is not configured on this installation.",
            status_code=409,
        )
    state = secrets.token_urlsafe(24)
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "access_type": "online",
        "prompt": "select_account",
    }
    response = RedirectResponse(f"{GOOGLE_AUTH_URL}?{urlencode(params)}")
    response.set_cookie(
        "aaiw_oauth_state",
        state,
        httponly=True,
        samesite="lax",
        secure=settings.secure_cookies,
        max_age=600,
        path="/",
    )
    return response


@router.get("/google/callback")
def google_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    db: Session = Depends(get_db),
) -> RedirectResponse:
    settings = get_settings()
    frontend = settings.frontend_origin.rstrip("/")
    if not settings.google_oauth_enabled:
        return RedirectResponse(f"{frontend}/login?error=google_disabled")
    if error:
        return RedirectResponse(f"{frontend}/login?error=google_cancelled")
    expected_state = request.cookies.get("aaiw_oauth_state")
    if not code or not state or not expected_state or not secrets.compare_digest(state, expected_state):
        return RedirectResponse(f"{frontend}/login?error=google_state")
    try:
        with httpx.Client(timeout=15.0) as client:
            token_response = client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "code": code,
                    "client_id": settings.google_client_id,
                    "client_secret": settings.google_client_secret,
                    "redirect_uri": settings.google_redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
            token_response.raise_for_status()
            access_token = token_response.json().get("access_token")
            if not access_token:
                raise ValueError("missing access token")
            userinfo = client.get(
                GOOGLE_USERINFO_URL, headers={"Authorization": f"Bearer {access_token}"}
            )
            userinfo.raise_for_status()
            info = userinfo.json()
    except (httpx.HTTPError, ValueError):
        return RedirectResponse(f"{frontend}/login?error=google_exchange")

    email = str(info.get("email", "")).lower()
    sub = str(info.get("sub", ""))
    if not email or not sub or info.get("email_verified") is False:
        return RedirectResponse(f"{frontend}/login?error=google_email")
    user = auth_service.upsert_google_user(db, sub=sub, email=email, name=str(info.get("name", "")))
    token, _ = auth_service.start_session(db, user, ip=client_ip(request), agent=user_agent(request))
    response = RedirectResponse(f"{frontend}/dashboard")
    _set_session_cookie(response, token)
    response.delete_cookie("aaiw_oauth_state", path="/")
    audit(db, action="auth.google_login", user_id=user.id, ip=client_ip(request))
    return response


@router.get("/admin-check")
def admin_check(user: User = Depends(require_admin)) -> dict:
    return {"ok": True, "role": user.role}
