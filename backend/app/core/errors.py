from __future__ import annotations

from fastapi import status


class AppError(Exception):
    """Domain error with a stable machine code and a safe, translatable message key.

    The client receives `{"error": {"code", "message", "details"}}`; `message` is a
    stable English fallback and `message_key` lets the UI localize it. Internal details
    (paths, SQL, stack traces) never leave the server.
    """

    def __init__(
        self,
        code: str,
        message: str,
        *,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        details: dict | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}


class NotFound(AppError):
    def __init__(self, what: str = "resource") -> None:
        super().__init__(
            "not_found",
            f"{what.capitalize()} not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )


class Forbidden(AppError):
    def __init__(self, message: str = "You do not have permission to do that.") -> None:
        super().__init__("forbidden", message, status_code=status.HTTP_403_FORBIDDEN)


class Unauthorized(AppError):
    def __init__(self, message: str = "Authentication required.") -> None:
        super().__init__(
            "unauthorized", message, status_code=status.HTTP_401_UNAUTHORIZED
        )


class ValidationFailed(AppError):
    def __init__(self, code: str, message: str, details: dict | None = None) -> None:
        super().__init__(
            code,
            message,
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            details=details,
        )


class RateLimited(AppError):
    def __init__(self) -> None:
        super().__init__(
            "rate_limited",
            "Too many attempts. Please wait and try again.",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )


class AIUnavailable(AppError):
    def __init__(self, message: str = "No AI provider is configured.") -> None:
        super().__init__("ai_unavailable", message, status_code=status.HTTP_409_CONFLICT)


class VerificationBlocked(AppError):
    def __init__(self, details: dict) -> None:
        super().__init__(
            "verification_blocked",
            "Export blocked: unresolved verification issues.",
            status_code=status.HTTP_409_CONFLICT,
            details=details,
        )
