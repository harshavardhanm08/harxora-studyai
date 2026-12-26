"""Security helpers: signed session tokens, rate limiting, headers, logging."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import secrets
import time
import uuid
from collections import defaultdict, deque

from fastapi import Request
from fastapi.responses import JSONResponse

logger = logging.getLogger("harxora.studyai")


# -- anonymous session tokens -------------------------------------------------
# A session token is "<session-id>.<hmac>" so a client cannot guess or forge
# another session's id and read their documents.

def issue_session_token(secret: str) -> tuple[str, str]:
    session_id = uuid.uuid4().hex
    return session_id, f"{session_id}.{sign(session_id, secret)}"


def sign(session_id: str, secret: str) -> str:
    return hmac.new(
        secret.encode("utf-8"), session_id.encode("utf-8"), hashlib.sha256
    ).hexdigest()[:32]


def verify_session_token(token: str | None, secret: str) -> str | None:
    if not token or "." not in token:
        return None
    session_id, _, signature = token.partition(".")
    if len(session_id) != 32 or not all(c in "0123456789abcdef" for c in session_id):
        return None
    expected = sign(session_id, secret)
    if not hmac.compare_digest(signature, expected):
        return None
    return session_id


def effective_secret(configured: str) -> str:
    """In development, fall back to a per-process random secret."""
    return configured.strip() or secrets.token_hex(32)


# -- rate limiting --------------------------------------------------------------

class RateLimiter:
    """Sliding-window limiter keyed by (bucket, client IP)."""

    def __init__(self) -> None:
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)

    def allow(self, bucket: str, client_ip: str, limit_per_minute: int) -> bool:
        now = time.monotonic()
        window = self._hits[(bucket, client_ip)]
        while window and now - window[0] > 60.0:
            window.popleft()
        if len(window) >= limit_per_minute:
            return False
        window.append(now)
        return True


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


# -- headers / logging ------------------------------------------------------------

def security_headers(is_production: bool) -> dict[str, str]:
    headers = {
        "Content-Security-Policy": (
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self' https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com; "
            "img-src 'self' data:; "
            "connect-src 'self'; "
            "object-src 'none'; base-uri 'self'; frame-ancestors 'none'; "
            "form-action 'self'"
        ),
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "strict-origin-when-cross-origin",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    }
    if is_production:
        headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return headers


def log_request(request_id: str, method: str, path: str, status: int,
                duration_ms: float) -> None:
    """Metadata-only JSON logs: never document text or questions."""
    logger.info(
        json.dumps(
            {
                "request_id": request_id,
                "method": method,
                "path": path,
                "status": status,
                "duration_ms": round(duration_ms, 1),
            }
        )
    )


def error_response(status: int, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"detail": message})
