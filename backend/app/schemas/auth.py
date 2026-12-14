from __future__ import annotations

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=200)
    display_name: str = Field(min_length=1, max_length=120)
    locale: str = Field(default="ar", pattern="^(ar|en)$")


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class ProfileOut(BaseModel):
    academic_title: str = ""
    institution: str = ""
    department: str = ""
    preferred_language: str = "ar"
    bio: str = ""


class ProfileUpdate(BaseModel):
    academic_title: str = Field(default="", max_length=120)
    institution: str = Field(default="", max_length=200)
    department: str = Field(default="", max_length=200)
    preferred_language: str = Field(default="ar", pattern="^(ar|en)$")
    bio: str = Field(default="", max_length=2000)


class UserOut(BaseModel):
    id: str
    email: str
    display_name: str
    role: str
    is_active: bool
    profile: ProfileOut | None = None
    workspace_id: str
    workspace_name: str


class AuthStatus(BaseModel):
    authenticated: bool
    user: UserOut | None = None
    google_oauth_enabled: bool = False
    registration_enabled: bool = True
    ai_provider: str = "none"
    ocr_available: bool = False


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=10, max_length=200)
