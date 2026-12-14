"""
Security utilities: HTTP security headers, safe CORS checks, and thread-safe rate limiting.
"""

from collections import deque
import os
import threading
import time
from urllib.parse import urlparse

from backend.core.config import RATE_LIMIT_REQUESTS, RATE_LIMIT_WINDOW_SECONDS

CONTENT_SECURITY_POLICY = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com https://cdnjs.cloudflare.com; "
    "font-src 'self' https://fonts.gstatic.com https://cdnjs.cloudflare.com https://cdn.jsdelivr.net data:; "
    "img-src 'self' data: blob:; "
    "connect-src 'self'; "
    "frame-ancestors 'none'; "
    "base-uri 'self'; "
    "form-action 'self'"
)

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), geolocation=(), payment=()",
    "Content-Security-Policy": CONTENT_SECURITY_POLICY,
}


def apply_security_headers(handler) -> None:
    """Attach baseline security headers to an HTTP response."""
    for name, value in SECURITY_HEADERS.items():
        handler.send_header(name, value)


def get_allowed_cors_origin(origin: str | None, request_host: str | None) -> str | None:
    """Return the Origin if it is same-origin or explicitly allowed via ALLOWED_ORIGINS."""
    if not origin:
        return None
    parsed = urlparse(origin)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return None

    # Allow exact same host (e.g., Vercel deployment domain or localhost)
    if request_host and parsed.netloc.lower() == request_host.lower():
        return origin

    configured = os.environ.get("ALLOWED_ORIGINS", "")
    allowed_set = {item.strip().rstrip("/").lower() for item in configured.split(",") if item.strip()}
    if origin.rstrip("/").lower() in allowed_set:
        return origin
    return None


def get_client_ip(handler) -> str:
    """Extract client IP address safely for rate limiting."""
    forwarded = handler.headers.get("X-Forwarded-For", "").strip()
    if forwarded:
        first_ip = forwarded.split(",")[0].strip()
        if first_ip:
            return first_ip
    if getattr(handler, "client_address", None):
        return str(handler.client_address[0])
    return "unknown"


class RateLimiter:
    """Thread-safe sliding-window in-memory rate limiter keyed by client IP."""

    def __init__(self, max_requests: int = RATE_LIMIT_REQUESTS, window_seconds: int = RATE_LIMIT_WINDOW_SECONDS):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = {}
        self._last_cleanup = time.monotonic()

    def check(self, key: str) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds)."""
        now = time.monotonic()
        cutoff = now - self.window_seconds

        with self._lock:
            # Periodic cleanup to prevent unbounded memory growth
            if now - self._last_cleanup > self.window_seconds * 2:
                stale_keys = [
                    k for k, q in self._buckets.items() if not q or q[-1] <= cutoff
                ]
                for k in stale_keys:
                    del self._buckets[k]
                self._last_cleanup = now

            bucket = self._buckets.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= self.max_requests:
                retry_after = max(1, int(self.window_seconds - (now - bucket[0])) + 1)
                return False, retry_after

            bucket.append(now)
            return True, 0


chat_rate_limiter = RateLimiter()
