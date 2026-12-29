from __future__ import annotations

from typing import Any, Optional


class UfriendsApiError(Exception):
    """Base error raised when Ufriends API v1 returns a non-2xx response."""

    def __init__(
        self,
        message: str,
        status_code: int,
        payload: Any = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.raw = payload
        self.error_code: Optional[int] = (
            payload.get("errorCode") if isinstance(payload, dict) else None
        )
        self.retry_after: Optional[int] = (
            payload.get("retryAfter") if isinstance(payload, dict) else None
        )
        self.required_scope: Optional[str] = (
            payload.get("requiredScope") if isinstance(payload, dict) else None
        )
        self.daily_limit: Optional[float] = (
            payload.get("dailyLimit") if isinstance(payload, dict) else None
        )
        self.daily_spent: Optional[float] = (
            payload.get("dailySpent") if isinstance(payload, dict) else None
        )
        self.remaining: Optional[float] = (
            payload.get("remaining") if isinstance(payload, dict) else None
        )


class AuthenticationError(UfriendsApiError):
    """Raised on HTTP 401 invalid, missing, expired, or revoked API key."""


class ScopeError(UfriendsApiError):
    """Raised on errorCode 4034 when a scoped API key lacks the required scope."""


class SpendLimitError(UfriendsApiError):
    """Raised on errorCode 4035 when a scoped API key hits its daily NGN spend cap."""


class SandboxRestrictionError(UfriendsApiError):
    """Raised on errorCode 4033 when an sk_test_ key accesses live-only resources."""


class RateLimitError(UfriendsApiError):
    """Raised on HTTP 429 / errorCode 4029."""


def build_api_error(message: str, status_code: int, payload: Any) -> UfriendsApiError:
    error_code = payload.get("errorCode") if isinstance(payload, dict) else None
    if status_code == 401:
        return AuthenticationError(message, status_code, payload)
    if status_code == 429 or error_code == 4029:
        return RateLimitError(message, status_code, payload)
    if error_code == 4034:
        return ScopeError(message, status_code, payload)
    if error_code == 4035:
        return SpendLimitError(message, status_code, payload)
    if error_code == 4033:
        return SandboxRestrictionError(message, status_code, payload)
    return UfriendsApiError(message, status_code, payload)
